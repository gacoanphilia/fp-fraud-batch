# ==============================================================================
# SKRIP TUNING: IMBALANCE, HYPERPARAMETER GBT, DAN THRESHOLD
# ==============================================================================
# Tujuan: mengurangi alarm palsu (false alarm) pada deteksi fraud.
#
# Tahap 1. Imbalance  : tanpa bobot, bobot sedang, bobot penuh, undersampling
# Tahap 2. Tuning GBT : 7 kombinasi hyperparameter memakai imbalance terbaik
# Tahap 3. Threshold  : bandingkan aturan F1, F0.5, dan target precision
#
# Semua keputusan HANYA memakai data latih (step 1-250) dan validasi (251-300).
# Data uji (301-400) tidak dibaca di sini; angka akhirnya dihitung fraud_model.py.
#
# Output: scripts/model_params.json                       -> dibaca fraud_model.py
#         data/processed/serving/tuning_results.csv       -> perbandingan tahap 1 & 2
#         data/processed/serving/tuning_threshold.csv     -> perbandingan tahap 3
#
# Tidak termasuk DAG (cukup sekali, hasilnya disimpan). Jalankan setelah ETL selesai:
#   python scripts/tune_model.py

import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402
from pyspark.ml.feature import VectorAssembler  # noqa: E402
from sklearn.metrics import average_precision_score, precision_recall_curve  # noqa: E402

from fraud_model import (  # noqa: E402
    LABEL, balance_train, feature_columns, make_gbt, metrics_at, pick_threshold, prepare, to_pandas_scores,
)

# Aturan threshold yang ditulis ke model_params.json. F0.5 = precision lebih diutamakan daripada recall.
THRESHOLD_RULE = "f0.5"
THRESHOLD_CANDIDATES = ["f1", "f0.5", "precision:0.30", "precision:0.50"]
# Alarm palsu dibandingkan pada recall yang sama supaya adil (recall model lama di data uji 34,7%)
RECALL_REF = 0.35

BASE = C.DEFAULT_PARAMS["gbt"]
IMBALANCE = [
    ("Bobot penuh (setelan awal)", dict(class_weight="full", neg_fraction=1.0)),
    ("Bobot sedang (akar rasio)", dict(class_weight="sqrt", neg_fraction=1.0)),
    ("Tanpa bobot", dict(class_weight="none", neg_fraction=1.0)),
    ("Undersampling normal 10%", dict(class_weight="none", neg_fraction=0.1)),
]
GBT_GRID = [
    dict(maxDepth=4, maxIter=100),
    dict(maxDepth=6, maxIter=60),
    dict(maxDepth=7, maxIter=60, minInstancesPerNode=50),
    dict(maxDepth=5, maxIter=120),
    dict(maxDepth=5, maxIter=120, stepSize=0.05),
    dict(maxDepth=5, maxIter=60, minInstancesPerNode=100),
    dict(maxDepth=6, maxIter=100, stepSize=0.05, minInstancesPerNode=50),
]


def fp_at_recall(y, p, target):
    """Jumlah alarm palsu paling sedikit yang dibutuhkan untuk mencapai recall tertentu."""
    prec, rec, thr = precision_recall_curve(y, p)
    i = np.where(rec[:-1] >= target)[0][-1]  # recall menurun -> indeks terakhir = threshold tertinggi
    return metrics_at(y, p, thr[i])["fp"]


def main():
    t0 = time.time()
    C.ensure_dirs()

    # Simpan hasil sebelum tuning sekali saja, untuk tabel sebelum vs sesudah di fraud_model.py
    old, baseline = C.SERVING_DIR / "model_metrics_cls.parquet", C.SERVING_DIR / "model_metrics_baseline.parquet"
    if old.exists() and not baseline.exists():
        shutil.copyfile(old, baseline)
        print(f">> [BASELINE] Hasil lama disalin ke {baseline.name}")

    spark = C.get_spark("paysim-fraud-tuning")
    feats = feature_columns()
    df = prepare(spark.read.parquet(str(C.FEATURES_PATH))).filter(F.col("step") <= C.TRAIN_END)
    # Pohon keputusan tidak butuh scaling, jadi fitur cukup digabung sekali lalu di-cache
    df = VectorAssembler(inputCols=feats, outputCol="features").transform(df).select("step", LABEL, "features")
    train = df.filter(F.col("step") < C.VALID_START).cache()
    valid = df.filter(F.col("step") >= C.VALID_START).cache()
    print(f">> [DATA] latih {train.count():,} baris | validasi {valid.count():,} baris (data uji tidak dipakai)")

    rows, best = [], None
    total = len(IMBALANCE) + len(GBT_GRID)

    def run(stage, name, params):
        nonlocal best
        t1 = time.time()
        data, _ = balance_train(train, params["class_weight"], params["neg_fraction"])
        data = data.cache()
        s = to_pandas_scores(make_gbt(params).fit(data).transform(valid))
        data.unpersist()
        y, p = s[LABEL].values, s["prob"].values
        m = metrics_at(y, p, pick_threshold(y, p, THRESHOLD_RULE))
        ap = average_precision_score(y, p)
        rows.append(dict(tahap=stage, percobaan=name, **params, valid_pr_auc=ap,
                         alarm_palsu_di_recall_35=fp_at_recall(y, p, RECALL_REF),
                         precision=m["precision"], recall=m["recall"], tp=m["tp"], fp=m["fp"],
                         detik=round(time.time() - t1)))
        # Ditulis tiap percobaan selesai, jadi hasil tidak hilang kalau proses terhenti
        pd.DataFrame(rows).to_csv(C.SERVING_DIR / "tuning_results.csv", index=False)
        print(f">> [{len(rows):2d}/{total}] {name:52s} PR-AUC validasi={ap:.4f}  "
              f"alarm palsu di recall 35%={rows[-1]['alarm_palsu_di_recall_35']:,}  ({rows[-1]['detik']}s)", flush=True)
        if best is None or ap > best["ap"]:
            best = dict(ap=ap, name=name, params=params, y=y, p=p)

    print(">> [TAHAP 1] Penanganan imbalance (hyperparameter GBT setelan awal)")
    for name, imb in IMBALANCE:
        run("1. imbalance", name, {**BASE, **imb})
    print(f">> [TAHAP 1] Terbaik: {best['name']}")

    print(">> [TAHAP 2] Hyperparameter GBT")
    imb = {k: best["params"][k] for k in ("class_weight", "neg_fraction")}
    for g in GBT_GRID:
        run("2. hyperparameter", ", ".join(f"{k}={v}" for k, v in g.items()), {**BASE, **imb, **g})
    print(f">> [TAHAP 2] Terbaik: {best['name']} (PR-AUC validasi {best['ap']:.4f}, "
          f"setelan awal {rows[0]['valid_pr_auc']:.4f})")

    print(">> [TAHAP 3] Aturan threshold pada model terbaik (data validasi)")
    thr_rows = []
    for rule in THRESHOLD_CANDIDATES:
        t = pick_threshold(best["y"], best["p"], rule)
        m = metrics_at(best["y"], best["p"], t)
        thr_rows.append(dict(aturan=rule, threshold=t, precision=m["precision"], recall=m["recall"], f1=m["f1"],
                             fraud_tertangkap=m["tp"], alarm_palsu=m["fp"],
                             alarm_palsu_per_fraud=m["fp"] / max(m["tp"], 1)))
    thr_df = pd.DataFrame(thr_rows)
    thr_df.to_csv(C.SERVING_DIR / "tuning_threshold.csv", index=False)
    print(thr_df.round(3).to_string(index=False))

    C.MODEL_PARAMS_PATH.write_text(
        json.dumps({"threshold_rule": THRESHOLD_RULE, "gbt": best["params"]}, indent=2) + "\n", encoding="utf-8")
    print(f">> [SIMPAN] {C.MODEL_PARAMS_PATH}")
    print(C.MODEL_PARAMS_PATH.read_text(encoding="utf-8"))
    spark.stop()
    print(f">> [SUKSES] Tuning selesai dalam {(time.time() - t0) / 60:.1f} menit. "
          "Lanjut: jalankan fraud_model.py lewat DAG.")


if __name__ == "__main__":
    main()
