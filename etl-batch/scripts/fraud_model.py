# ==============================================================================
# SKRIP MODELING & SCORING: KLASIFIKASI FRAUD (SPARK MLLIB)
# ==============================================================================
#
# - Data   : hasil ETL (TRANSFER & CASH_OUT, step 1-STEP_MAX)
# - Split  : berdasarkan waktu (step), bukan acak
#             latih   : step 1 .. VALID_START-1
#             validasi: step VALID_START .. TRAIN_END  -> pilih model & threshold
#             uji     : step TRAIN_END+1 .. STEP_MAX   -> angka akhir yang dilaporkan
# - Imbalance: class weight (dihitung dari data latih saja) + opsi undersampling data latih
# - Model  : Logistic Regression, Random Forest, Gradient-Boosted Trees
# - Metrik : PR-AUC (utama), ROC-AUC, precision, recall, F1, confusion matrix
# - Output : model terbaik (models/model_fraud) + tabel hasil evaluasi & skor (di-load ke PostgreSQL)
#
# Jalankan:  python scripts/fraud_model.py

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402
from pyspark.ml import Pipeline  # noqa: E402
from pyspark.ml.feature import VectorAssembler, StandardScaler  # noqa: E402
from pyspark.ml.classification import (  # noqa: E402
    LogisticRegression, RandomForestClassifier, GBTClassifier,
)
from pyspark.ml.functions import vector_to_array  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    average_precision_score, roc_auc_score, precision_recall_curve,
)

LABEL = "isFraud"

# Kolom skor per model di tabel trx_scored
MODEL_PROB_COLS = {
    "Logistic Regression": "prob_lr",
    "Random Forest": "prob_rf",
    "Gradient-Boosted Trees": "prob_gbt",
}

# Nama fitur yang mudah dibaca (tabel feature_importance)
FEATURE_LABELS = {
    "log_amount": "Nominal (log)",
    "is_transfer": "Jenis = TRANSFER",
    "log_dest_prior": "Riwayat akun tujuan (log)",
    "dest_is_new": "Akun tujuan baru",
    "hour_sin": "Jam dalam hari (sin)",
    "hour_cos": "Jam dalam hari (cos)",
    "err_balance_orig": "Selisih saldo pengirim",
    "err_balance_dest": "Selisih saldo penerima",
}


def feature_columns():
    cols = ["log_amount", "is_transfer", "log_dest_prior", "dest_is_new"]
    if C.USE_HOUR_FEATURE:
        cols += ["hour_sin", "hour_cos"]
    if C.USE_BALANCE_FEATURES:
        cols += ["err_balance_orig", "err_balance_dest"]
    return cols


def prepare(df):
    angle = 2 * np.pi * F.col("hour_of_day") / 24
    return (df.withColumn("is_transfer", (F.col("type") == "TRANSFER").cast("int"))  # encoding 2 kategori
              .withColumn("log_dest_prior", F.log1p("dest_prior_count"))
              .withColumn("hour_sin", F.sin(angle))
              .withColumn("hour_cos", F.cos(angle)))


def to_pandas_scores(pred_df, extra_cols=()):
    out = pred_df.select(*extra_cols, LABEL, vector_to_array("probability")[1].alias("prob"))
    return out.toPandas()


def metrics_at(y, p, thr):
    pred = (p >= thr).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=precision, recall=recall, f1=f1)


def best_f1_threshold(y, p):
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec[:-1] * rec[:-1] / np.clip(prec[:-1] + rec[:-1], 1e-12, None)
    i = int(np.nanargmax(f1))
    return float(thr[i])


def threshold_table(name, y, p):
    rows = []
    # Langkah 0,01 untuk 0,01-0,89 dan 0,001 untuk 0,900-0,999 (skor model ber-class weight menumpuk di atas 0,9)
    grid = np.concatenate([np.arange(0.01, 0.90, 0.01), np.arange(0.900, 1.0, 0.001)])
    for t in np.round(grid, 3):
        m = metrics_at(y, p, t)
        rows.append(dict(model=name, threshold=float(t), **m))
    return rows


def main():
    t0 = time.time()
    spark = C.get_spark("paysim-fraud-model")

    df = prepare(spark.read.parquet(str(C.FEATURES_PATH)))
    feats = feature_columns()
    print(f">> [FITUR] {feats}")

    train = df.filter(F.col("step") < C.VALID_START)
    valid = df.filter((F.col("step") >= C.VALID_START) & (F.col("step") <= C.TRAIN_END))
    test = df.filter(F.col("step") > C.TRAIN_END)

    if C.TRAIN_NEG_FRACTION < 1.0:  # undersampling HANYA di data latih
        train = train.sampleBy(LABEL, fractions={0: C.TRAIN_NEG_FRACTION, 1: 1.0}, seed=C.SEED)

    # Class weight dari data latih saja (tidak menyentuh validasi/uji -> tanpa leakage)
    counts = {r[LABEL]: r["count"] for r in train.groupBy(LABEL).count().collect()}
    n, n_pos, n_neg = counts[0] + counts[1], counts[1], counts[0]
    w_pos, w_neg = n / (2 * n_pos), n / (2 * n_neg)
    train = train.withColumn("w", F.when(F.col(LABEL) == 1, w_pos).otherwise(w_neg)).cache()
    print(f">> [SPLIT] latih {n:,} baris ({n_pos:,} fraud) | bobot fraud={w_pos:.1f}, normal={w_neg:.3f}")
    for nm, d in (("validasi", valid), ("uji", test)):
        r = d.agg(F.count("*").alias("n"), F.sum(LABEL).alias("f")).first()
        print(f">>         {nm} {r['n']:,} baris ({r['f']:,} fraud)")

    assembler = VectorAssembler(inputCols=feats, outputCol="raw_features")
    scaler = StandardScaler(inputCol="raw_features", outputCol="features", withMean=True, withStd=True)
    models = {
        "Logistic Regression": LogisticRegression(labelCol=LABEL, weightCol="w", maxIter=100),
        "Random Forest": RandomForestClassifier(labelCol=LABEL, weightCol="w", numTrees=C.RF_TREES,
                                                maxDepth=10, seed=C.SEED),
        "Gradient-Boosted Trees": GBTClassifier(labelCol=LABEL, weightCol="w", maxIter=C.GBT_ITER,
                                                maxDepth=5, seed=C.SEED),
    }

    valid_pd_cache, results, fitted = {}, [], {}
    test_cols = ["tx_id", "step", "hour_of_day", "type", "amount", "nameOrig", "nameDest",
                 "dest_prior_count", "dest_is_new", "isFlaggedFraud"]
    test = test.cache()
    test_scores = {}
    thr_rows, pr_rows, cm_rows, fi_rows = [], [], [], []

    for name, est in models.items():
        t1 = time.time()
        pipe = Pipeline(stages=[assembler, scaler, est]).fit(train)
        fitted[name] = pipe
        v = to_pandas_scores(pipe.transform(valid))
        thr = best_f1_threshold(v[LABEL].values, v["prob"].values)
        v_ap = average_precision_score(v[LABEL], v["prob"])

        tp = to_pandas_scores(pipe.transform(test), extra_cols=test_cols if not test_scores else ["tx_id"])
        test_scores[name] = tp
        y, p = tp[LABEL].values, tp["prob"].values
        m = metrics_at(y, p, thr)
        res = dict(task="klasifikasi", model=name, pr_auc=average_precision_score(y, p),
                   roc_auc=roc_auc_score(y, p), threshold=thr, valid_pr_auc=v_ap, **m,
                   n_test=len(y), fraud_test=int(y.sum()), train_seconds=round(time.time() - t1, 1),
                   feature_set=", ".join(FEATURE_LABELS[f] for f in feats))
        results.append(res)
        print(f">> [MODEL] {name:24s} PR-AUC uji={res['pr_auc']:.3f}  ROC-AUC={res['roc_auc']:.3f}  "
              f"P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} thr={thr:.2f}  "
              f"({res['train_seconds']}s)")

        thr_rows += threshold_table(name, y, p)
        prec, rec, _ = precision_recall_curve(y, p)
        idx = np.unique(np.linspace(0, len(prec) - 1, 300).astype(int))
        pr_rows += [dict(model=name, point_id=j, precision=float(prec[i]), recall=float(rec[i])) for j, i in enumerate(idx)]
        cm_rows += [dict(model=name, actual=a, predicted=b, n=m[k]) for a, b, k in
                    [("Fraud", "Fraud", "tp"), ("Normal", "Fraud", "fp"), ("Fraud", "Normal", "fn"), ("Normal", "Normal", "tn")]]
        last = pipe.stages[-1]
        if hasattr(last, "featureImportances"):
            imp = last.featureImportances.toArray()
            fi_rows += [dict(model=name, feature=FEATURE_LABELS[f], importance=float(v_)) for f, v_ in zip(feats, imp)]
        elif hasattr(last, "coefficients"):
            coef = np.abs(last.coefficients.toArray())
            coef = coef / coef.sum() if coef.sum() else coef
            fi_rows += [dict(model=name, feature=FEATURE_LABELS[f], importance=float(v_)) for f, v_ in zip(feats, coef)]

    # Baseline: aturan lama isFlaggedFraud
    base = test_scores["Logistic Regression"]
    yb, pb = base[LABEL].values, base["isFlaggedFraud"].values.astype(float)
    mb = metrics_at(yb, pb, 0.5)
    results.append(dict(task="klasifikasi", model="Aturan isFlaggedFraud", pr_auc=average_precision_score(yb, pb),
                        roc_auc=roc_auc_score(yb, pb), threshold=0.5, valid_pr_auc=np.nan, **mb,
                        n_test=len(yb), fraud_test=int(yb.sum()), train_seconds=0.0, feature_set="aturan simulasi"))
    cm_rows += [dict(model="Aturan isFlaggedFraud", actual=a, predicted=b, n=mb[k]) for a, b, k in
                [("Fraud", "Fraud", "tp"), ("Normal", "Fraud", "fp"), ("Fraud", "Normal", "fn"), ("Normal", "Normal", "tn")]]

    res_df = pd.DataFrame(results)
    best = res_df[res_df.model != "Aturan isFlaggedFraud"].sort_values("valid_pr_auc", ascending=False).iloc[0]["model"]
    res_df["is_best"] = res_df.model == best
    print(f">> [TERBAIK] {best} (dipilih dari PR-AUC data validasi)")

    # Simpan model terbaik
    model_path = C.MODEL_DIR / "model_fraud"
    fitted[best].write().overwrite().save(str(model_path))
    print(f">> [SIMPAN] Model terbaik -> {model_path}")

    # SCORING data uji dengan model terbaik
    thr = float(res_df.loc[res_df.model == best, "threshold"].iloc[0])
    scored = test_scores["Logistic Regression"][test_cols + [LABEL]].copy()
    # Skor ketiga model (untuk dashboard tab 5 "pilih model"); kolom fraud_prob = model terbaik
    for name, col in MODEL_PROB_COLS.items():
        p = test_scores[name][["tx_id", "prob"]].rename(columns={"prob": col})
        scored = scored.merge(p, on="tx_id", how="left")
    best_p = test_scores[best][["tx_id", "prob"]]
    scored = scored.merge(best_p, on="tx_id", how="left")
    scored = scored.rename(columns={"prob": "fraud_prob", LABEL: "is_fraud", "isFlaggedFraud": "is_flagged_fraud",
                                    "nameOrig": "name_orig", "nameDest": "name_dest"})
    scored["pred_fraud"] = (scored.fraud_prob >= thr).astype(int)
    scored["risk_label"] = np.select([scored.fraud_prob >= thr, scored.fraud_prob >= thr / 2],
                                     ["Tinggi", "Sedang"], default="Rendah")
    scored["model"] = best
    C.save_serving(scored, "trx_scored")
    C.save_serving(res_df, "model_metrics_cls")
    C.save_serving(pd.DataFrame(thr_rows), "threshold_table")
    C.save_serving(pd.DataFrame(pr_rows), "pr_curve")
    C.save_serving(pd.DataFrame(cm_rows), "confusion_matrix")
    C.save_serving(pd.DataFrame(fi_rows), "feature_importance")

    spark.stop()
    print(f">> [SUKSES] Modeling & scoring selesai dalam {time.time() - t0:.0f} detik")


if __name__ == "__main__":
    main()