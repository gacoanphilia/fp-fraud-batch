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
# - Tuning : setelan GBT & aturan threshold dibaca dari scripts/model_params.json
#             (hasil scripts/tune_model.py). Tanpa file itu, dipakai setelan awal.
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


def pick_threshold(y, p, rule="f1"):
    """Pilih threshold dari data VALIDASI.

    "f1"             : seimbang antara precision dan recall
    "f0.5"           : precision lebih diutamakan (alarm palsu lebih sedikit)
    "precision:0.30" : recall tertinggi dengan syarat precision validasi minimal 30%
    """
    prec, rec, thr = precision_recall_curve(y, p)
    prec, rec = prec[:-1], rec[:-1]
    if rule.startswith("precision:"):
        target = float(rule.split(":")[1])
        ok = np.where((prec >= target) & (rec > 0))[0]
        if len(ok):
            return float(thr[ok[np.argmax(rec[ok])]])
        print(f">> [THRESHOLD] Precision {target:.0%} tidak tercapai di validasi, memakai f0.5")
        rule = "f0.5"
    beta2 = float(rule[1:]) ** 2  # "f1" -> 1, "f0.5" -> 0,25
    score = (1 + beta2) * prec * rec / np.clip(beta2 * prec + rec, 1e-12, None)
    return float(thr[int(np.argmax(score))])


def balance_train(train, class_weight="full", neg_fraction=1.0):
    """Tangani imbalance di data latih: undersampling kelas normal lalu class weight (kolom "w")."""
    if neg_fraction < 1.0:
        train = train.sampleBy(LABEL, fractions={0: neg_fraction, 1: 1.0}, seed=C.SEED)
    counts = {r[LABEL]: r["count"] for r in train.groupBy(LABEL).count().collect()}
    n_neg, n_pos = counts[0], counts[1]
    n = n_neg + n_pos
    if class_weight == "full":      # kedua kelas berbobot total sama
        w_pos, w_neg = n / (2 * n_pos), n / (2 * n_neg)
    elif class_weight == "sqrt":    # bobot sedang: akar dari rasio normal/fraud
        w_pos, w_neg = float(np.sqrt(n_neg / n_pos)), 1.0
    elif class_weight == "none":
        w_pos, w_neg = 1.0, 1.0
    else:
        raise ValueError(f"class_weight tidak dikenal: {class_weight}")
    info = dict(n=n, n_pos=n_pos, w_pos=w_pos, w_neg=w_neg)
    return train.withColumn("w", F.when(F.col(LABEL) == 1, w_pos).otherwise(w_neg)), info


def make_gbt(g):
    return GBTClassifier(labelCol=LABEL, weightCol="w", maxIter=int(g["maxIter"]), maxDepth=int(g["maxDepth"]),
                         stepSize=float(g["stepSize"]), minInstancesPerNode=int(g["minInstancesPerNode"]),
                         seed=C.SEED)


def threshold_table(name, y, p):
    rows = []
    # Langkah 0,001 di kedua ujung: skor model berbobot penuh menumpuk di atas 0,9,
    # sedangkan skor model tanpa bobot / bobot sedang banyak yang di bawah 0,1.
    grid = np.concatenate([np.arange(0.001, 0.10, 0.001), np.arange(0.10, 0.90, 0.01), np.arange(0.900, 1.0, 0.001)])
    for t in np.round(grid, 3):
        m = metrics_at(y, p, t)
        rows.append(dict(model=name, threshold=float(t), **m))
    return rows


def print_comparison(res_df):
    """Tampilkan hasil sebelum vs sesudah tuning (baseline disalin otomatis oleh tune_model.py)."""
    path = C.SERVING_DIR / "model_metrics_baseline.parquet"
    if not path.exists():
        return
    cols = ["model", "pr_auc", "threshold", "precision", "recall", "f1", "tp", "fp"]
    a, b = pd.read_parquet(path)[cols], res_df[cols]
    both = pd.concat([a.assign(versi="sebelum"), b.assign(versi="sesudah")])
    both = both[both.model.isin(MODEL_PROB_COLS)].sort_values(["model", "versi"])
    both["alarm_palsu_per_fraud"] = both.fp / both.tp.clip(lower=1)
    print(">> [BANDING] Data uji, sebelum vs sesudah tuning (tp = fraud tertangkap, fp = alarm palsu)")
    print(both.round(3).to_string(index=False))


def main():
    t0 = time.time()
    params = C.load_model_params()
    rule, gbt = params["threshold_rule"], params["gbt"]
    print(f">> [PARAM] threshold={rule} | GBT={gbt}")
    spark = C.get_spark("paysim-fraud-model")

    df = prepare(spark.read.parquet(str(C.FEATURES_PATH)))
    feats = feature_columns()
    print(f">> [FITUR] {feats}")

    train = df.filter(F.col("step") < C.VALID_START)
    valid = df.filter((F.col("step") >= C.VALID_START) & (F.col("step") <= C.TRAIN_END))
    test = df.filter(F.col("step") > C.TRAIN_END)

    # Imbalance ditangani HANYA di data latih (tidak menyentuh validasi/uji -> tanpa leakage).
    # LR & RF = model pembanding dengan bobot penuh; GBT memakai setelan hasil tuning.
    train_full, i1 = balance_train(train, "full", C.TRAIN_NEG_FRACTION)
    train_gbt, i2 = balance_train(train, gbt["class_weight"], gbt["neg_fraction"])
    for nm, i in (("LR & RF", i1), ("GBT", i2)):
        print(f">> [SPLIT] latih {nm:7s} {i['n']:,} baris ({i['n_pos']:,} fraud) | "
              f"bobot fraud={i['w_pos']:.1f}, normal={i['w_neg']:.3f}")
    for nm, d in (("validasi", valid), ("uji", test)):
        r = d.agg(F.count("*").alias("n"), F.sum(LABEL).alias("f")).first()
        print(f">>         {nm} {r['n']:,} baris ({r['f']:,} fraud)")

    assembler = VectorAssembler(inputCols=feats, outputCol="raw_features")
    scaler = StandardScaler(inputCol="raw_features", outputCol="features", withMean=True, withStd=True)
    models = {
        "Logistic Regression": LogisticRegression(labelCol=LABEL, weightCol="w", maxIter=100),
        "Random Forest": RandomForestClassifier(labelCol=LABEL, weightCol="w", numTrees=C.RF_TREES,
                                                maxDepth=10, seed=C.SEED),
        "Gradient-Boosted Trees": make_gbt(gbt),
    }

    valid_pd_cache, results, fitted = {}, [], {}
    test_cols = ["tx_id", "step", "hour_of_day", "type", "amount", "nameOrig", "nameDest",
                 "dest_prior_count", "dest_is_new", "isFlaggedFraud"]
    test = test.cache()
    test_scores = {}
    thr_rows, pr_rows, cm_rows, fi_rows = [], [], [], []

    for name, est in models.items():
        t1 = time.time()
        data = (train_gbt if name == "Gradient-Boosted Trees" else train_full).cache()
        pipe = Pipeline(stages=[assembler, scaler, est]).fit(data)
        fitted[name] = pipe
        v = to_pandas_scores(pipe.transform(valid))
        thr = pick_threshold(v[LABEL].values, v["prob"].values, rule)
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
              f"P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} thr={thr:.3f}  "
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
    print_comparison(res_df)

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