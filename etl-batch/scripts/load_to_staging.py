# ==============================================================================
# SKRIP LOAD: HASIL PIPELINE -> TABEL STAGING DI POSTGRESQL
# ==============================================================================
# Membaca tabel hasil (data/processed/serving/*.parquet) lalu menulisnya ke tabel
# staging_* di database fraud_warehouse (ditimpa setiap run).
# Pemindahan staging -> tabel final dilakukan task 'upsert_warehouse' di DAG
# (sql/upsert_warehouse.sql) dengan INSERT ... ON CONFLICT.
#
# Dimuat dengan perintah COPY lewat psycopg2 (cepat untuk ±750 ribu baris dan
# tidak perlu mengunduh driver JDBC).
#
# Jalankan:  python scripts/load_to_staging.py

import io
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

import pandas as pd  # noqa: E402
import psycopg2  # noqa: E402

# File <nama>.parquet -> tabel staging_<nama>. Metrik model dimuat terpisah di main()
# karena nama filenya (model_metrics_cls) berbeda dari nama tabelnya (model_metrics).
TABLES = [
    "trx_scored", "hourly_summary", "confusion_matrix", "threshold_table",
    "pr_curve", "feature_importance", "data_quality", "eda_by_type", "eda_amount_bins",
    "eda_amount_stats", "eda_by_hour", "eda_flagged", "eda_dest_new",
]


def pg_type(dtype):
    k = getattr(dtype, "kind", "O")
    if k in "iu":
        return "BIGINT"
    if k == "f":
        return "DOUBLE PRECISION"
    if k == "b":
        return "BOOLEAN"
    return "TEXT"


def write_staging(cur, name, df, chunk=200_000):
    """DROP + CREATE staging_<name>, lalu COPY isinya (mode overwrite)."""
    table = f"staging_{name}"
    cols = ", ".join(f'"{c}" {pg_type(df[c].dtype)}' for c in df.columns)
    cur.execute(f"DROP TABLE IF EXISTS {table}")
    cur.execute(f"CREATE TABLE {table} ({cols})")
    collist = ", ".join(f'"{c}"' for c in df.columns)
    for start in range(0, len(df), chunk):
        buf = io.StringIO()
        df.iloc[start:start + chunk].to_csv(buf, index=False, header=False, na_rep="")
        buf.seek(0)
        cur.copy_expert(f"COPY {table} ({collist}) FROM STDIN WITH (FORMAT csv, NULL '')", buf)
    print(f">> [LOAD] {table:30s} {len(df):>9,} baris")


def main():
    t0 = time.time()
    missing = [t for t in TABLES + ["model_metrics_cls"] if not (C.SERVING_DIR / f"{t}.parquet").exists()]
    if missing:
        raise FileNotFoundError(f"Hasil belum lengkap di {C.SERVING_DIR}: {missing}. "
                                "Jalankan ETL dan modeling dulu.")
    print(f">> [LOAD] Menulis ke PostgreSQL {C.PG_HOST}:{C.PG_PORT}/{C.PG_DB} (tabel staging)")
    conn = psycopg2.connect(host=C.PG_HOST, port=C.PG_PORT, dbname=C.PG_DB,
                            user=C.PG_USER, password=C.PG_PASSWORD)
    with conn, conn.cursor() as cur:
        for name in TABLES:
            write_staging(cur, name, pd.read_parquet(C.SERVING_DIR / f"{name}.parquet"))
        write_staging(cur, "model_metrics", pd.read_parquet(C.SERVING_DIR / "model_metrics_cls.parquet"))
    conn.close()
    print(f">> [SUKSES] Load ke staging selesai dalam {time.time() - t0:.0f} detik")


if __name__ == "__main__":
    main()
