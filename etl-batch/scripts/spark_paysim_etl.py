# ==============================================================================
# SKRIP TRANSFORMASI PYSPARK: PAYSIM (EXTRACT + TRANSFORM)
# ==============================================================================
# 1. Extract    : baca CSV PaySim mentah dengan skema eksplisit
# 2. Validasi   : cek null, duplikat, nilai aneh -> tabel data_quality
# 3. EDA        : agregasi groupBy pada SELURUH data -> tabel eda_* & hourly_summary
# 4. Preprocess : ambil step 1-STEP_MAX, fokus TRANSFER & CASH_OUT
# 5. Fitur      : log nominal, jam dalam hari, riwayat akun tujuan (WINDOW FUNCTION)
# 6. Simpan     : data fitur -> Parquet (dibaca tahap modeling)
#
# Jalankan:  python scripts/spark_paysim_etl.py
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

from pyspark.sql import functions as F, Window  # noqa: E402
from pyspark.sql.types import (  # noqa: E402
    StructType, StructField, IntegerType, StringType, DoubleType,
)

SCHEMA = StructType([
    StructField("step", IntegerType(), False),
    StructField("type", StringType(), False),
    StructField("amount", DoubleType(), False),
    StructField("nameOrig", StringType(), False),
    StructField("oldbalanceOrg", DoubleType(), False),
    StructField("newbalanceOrig", DoubleType(), False),
    StructField("nameDest", StringType(), False),
    StructField("oldbalanceDest", DoubleType(), False),
    StructField("newbalanceDest", DoubleType(), False),
    StructField("isFraud", IntegerType(), False),
    StructField("isFlaggedFraud", IntegerType(), False),
])
VALID_TYPES = ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]


def extract(spark):
    print(f">> [EXTRACT] Membaca data PaySim MENTAH dari: {C.RAW_CSV}")
    if not C.RAW_CSV.exists():
        raise FileNotFoundError(
            f"CSV tidak ditemukan: {C.RAW_CSV}\n"
            "Unduh dari https://www.kaggle.com/datasets/ealaxi/paysim1 lalu taruh di data/raw/"
        )
    return spark.read.csv(str(C.RAW_CSV), header=True, schema=SCHEMA)


def validate(df):
    """Pemeriksaan kualitas data. Anomali dicatat, tidak langsung dihapus."""
    print(">> [VALIDASI] Memeriksa kualitas data (null, duplikat, rentang nilai)...")
    total = df.count()
    null_counts = df.select([F.sum(F.col(c).isNull().cast("int")).alias(c) for c in df.columns]).first().asDict()
    total_null = int(sum(v or 0 for v in null_counts.values()))
    dup = total - df.dropDuplicates().count()
    s = df.agg(
        F.min("step").alias("step_min"), F.max("step").alias("step_max"),
        F.sum((F.col("amount") < 0).cast("int")).alias("neg_amount"),
        F.sum((F.col("amount") == 0).cast("int")).alias("zero_amount"),
        F.sum((~F.col("type").isin(VALID_TYPES)).cast("int")).alias("bad_type"),
        F.sum((~F.col("isFraud").isin(0, 1)).cast("int")).alias("bad_label"),
        F.sum(F.col("isFraud")).alias("n_fraud"),
        F.sum(F.col("isFlaggedFraud")).alias("n_flagged"),
        F.sum((F.col("nameDest").startswith("M") & (F.col("type") != "PAYMENT")).cast("int")).alias("merchant_non_payment"),
    ).first().asDict()

    def idn(v):
        return f"{v:,}".replace(",", ".")

    rows = [
        ("Jumlah baris", idn(total), "info"),
        ("Nilai kosong (null)", idn(total_null), "ok" if total_null == 0 else "cek"),
        ("Baris duplikat", idn(dup), "ok" if dup == 0 else "cek"),
        ("Rentang step", f"{s['step_min']}–{s['step_max']}", "info"),
        ("Nominal negatif", idn(s['neg_amount']), "ok" if s["neg_amount"] == 0 else "cek"),
        ("Nominal = 0", idn(s['zero_amount']), "dicatat"),
        ("Jenis transaksi tidak dikenal", idn(s['bad_type']), "ok" if s["bad_type"] == 0 else "cek"),
        ("Label isFraud di luar 0/1", idn(s['bad_label']), "ok" if s["bad_label"] == 0 else "cek"),
        ("Akun merchant (M) di luar PAYMENT", idn(s['merchant_non_payment']), "ok" if s["merchant_non_payment"] == 0 else "cek"),
        ("Transaksi fraud", idn(s['n_fraud']), "info"),
        ("Ditandai isFlaggedFraud", idn(s['n_flagged']), "info"),
    ]
    import pandas as pd
    dq = pd.DataFrame(rows, columns=["pemeriksaan", "hasil", "status"])
    print(dq.to_string(index=False))
    C.save_serving(dq, "data_quality")
    return total


def eda(df):
    """Agregasi EDA pada seluruh data (sebelum filter), hasilnya tabel kecil yang disimpan ke warehouse."""
    import pandas as pd
    print(">> [EDA] Agregasi per jenis transaksi, nominal, dan waktu...")

    by_type = (df.groupBy("type").agg(
        F.count("*").alias("n_tx"),
        F.sum("isFraud").alias("n_fraud"),
        F.sum("amount").alias("total_amount"),
        F.sum(F.when(F.col("isFraud") == 1, F.col("amount")).otherwise(0)).alias("fraud_amount"),
        F.percentile_approx("amount", 0.5).alias("median_amount"),
    ).withColumn("fraud_rate", F.col("n_fraud") / F.col("n_tx"))).toPandas()
    C.save_serving(by_type.sort_values("n_tx", ascending=False), "eda_by_type")

    # Distribusi nominal (bin log10, lebar 0.25) fraud vs normal
    bins = (df.withColumn("bin", F.floor(F.log10(F.col("amount") + 1) * 4) / 4)
              .groupBy("bin", F.col("isFraud").alias("is_fraud")).agg(F.count("*").alias("n_tx"))).toPandas()
    C.save_serving(bins.sort_values(["is_fraud", "bin"]), "eda_amount_bins")

    # Statistik nominal fraud vs normal
    amt = (df.groupBy(F.col("isFraud").alias("is_fraud")).agg(
        F.count("*").alias("n"),
        F.mean("amount").alias("mean_amount"),
        F.percentile_approx("amount", 0.5).alias("median_amount"),
        F.percentile_approx("amount", 0.9).alias("p90_amount"),
        F.max("amount").alias("max_amount"),
    )).toPandas()
    C.save_serving(amt, "eda_amount_stats")

    # Ringkasan per jam (seluruh 743 step) -> analisis pola waktu
    hourly = (df.groupBy("step").agg(
        F.count("*").alias("n_tx"),
        F.sum("isFraud").alias("n_fraud"),
        F.sum("amount").alias("total_amount"),
        F.sum(F.col("type").isin(C.MODEL_TYPES).cast("int")).alias("n_transfer_cashout"),
    ).withColumn("hour_of_day", (F.col("step") - 1) % 24)
     .withColumn("day", ((F.col("step") - 1) / 24).cast("int") + 1)).toPandas()
    C.save_serving(hourly.sort_values("step"), "hourly_summary")

    by_hour = (df.withColumn("hour_of_day", (F.col("step") - 1) % 24)
                 .groupBy("hour_of_day").agg(F.count("*").alias("n_tx"), F.sum("isFraud").alias("n_fraud"))
                 .withColumn("fraud_rate", F.col("n_fraud") / F.col("n_tx"))).toPandas()
    C.save_serving(by_hour.sort_values("hour_of_day"), "eda_by_hour")

    # Seberapa baik aturan lama isFlaggedFraud?
    flag = (df.groupBy(F.col("isFraud").alias("is_fraud"), F.col("isFlaggedFraud").alias("is_flagged_fraud"))
              .agg(F.count("*").alias("n_tx"))).toPandas()
    C.save_serving(flag, "eda_flagged")
    return by_type


def transform(df):
    print(f">> [TRANSFORM] Ambil step 1-{C.STEP_MAX}, fokus TRANSFER & CASH_OUT, buat fitur...")
    df = df.filter(F.col("step") <= C.STEP_MAX)

    # Riwayat akun tujuan (WINDOW FUNCTION):
    # berapa kali akun tujuan sudah menerima transaksi pada jam-jam SEBELUMNYA.
    # rangeBetween(..., -1) -> transaksi di jam yang sama/sesudahnya tidak ikut dihitung,
    # jadi tidak ada informasi dari masa depan.
    w = Window.partitionBy("nameDest").orderBy("step").rangeBetween(Window.unboundedPreceding, -1)
    df = (df.withColumn("dest_prior_count", F.count(F.lit(1)).over(w))
            .withColumn("dest_is_new", (F.col("dest_prior_count") == 0).cast("int")))

    df = (df.filter(F.col("type").isin(C.MODEL_TYPES))
            # ID transaksi stabil (PaySim tidak punya ID): hash dari kolom yang membedakan transaksi.
            # Stabil antar-run, jadi aman dipakai sebagai PRIMARY KEY untuk UPSERT di PostgreSQL.
            .withColumn("tx_id", F.xxhash64("step", "type", "amount", "nameOrig", "nameDest"))
            .withColumn("hour_of_day", (F.col("step") - 1) % 24)
            .withColumn("log_amount", F.log1p("amount"))
            # Fitur saldo ("selisih saldo") hanya untuk skenario pembanding
            .withColumn("err_balance_orig", F.col("newbalanceOrig") + F.col("amount") - F.col("oldbalanceOrg"))
            .withColumn("err_balance_dest", F.col("oldbalanceDest") + F.col("amount") - F.col("newbalanceDest")))

    cols = ["tx_id", "step", "hour_of_day", "type", "amount", "log_amount", "nameOrig", "nameDest",
            "dest_prior_count", "dest_is_new", "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest",
            "newbalanceDest", "err_balance_orig", "err_balance_dest", "isFlaggedFraud", "isFraud"]
    return df.select(*cols)


def main():
    t0 = time.time()
    C.ensure_dirs()
    spark = C.get_spark("paysim-etl")
    raw = extract(spark).cache()
    validate(raw)
    eda(raw)

    feat = transform(raw)
    print(f">> [SIMPAN] Data fitur -> {C.FEATURES_PATH}")
    feat.write.mode("overwrite").parquet(str(C.FEATURES_PATH))

    saved = spark.read.parquet(str(C.FEATURES_PATH))
    summary = saved.groupBy("type").agg(F.count("*").alias("n"), F.sum("isFraud").alias("fraud")).toPandas()
    print(summary.to_string(index=False))

    # Ringkasan fitur akun tujuan baru vs fraud (tabel eda_dest_new)
    dn = saved.groupBy("dest_is_new", F.col("isFraud").alias("is_fraud")).agg(F.count("*").alias("n_tx")).toPandas()
    C.save_serving(dn, "eda_dest_new")

    spark.stop()
    print(f">> [SUKSES] Extract & Transform selesai dalam {time.time() - t0:.0f} detik")


if __name__ == "__main__":
    main()
