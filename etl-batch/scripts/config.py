# ==============================================================================
# KONFIGURASI BERSAMA PIPELINE BATCH: PAYSIM FRAUD DETECTION
# ==============================================================================
# Semua nilai punya default yang cocok untuk container Airflow (docker-compose),
# dan bisa diubah lewat environment variable kalau dijalankan di laptop.
import json
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Lokasi folder
# ---------------------------------------------------------------------------
# Di Docker/Airflow: /opt/airflow. Di laptop: folder etl-batch/.
PROJECT_DIR = Path(os.getenv("PROJECT_DIR", Path(__file__).resolve().parents[1]))
DATA_DIR = Path(os.getenv("DATA_DIR", PROJECT_DIR / "data"))
# Nama asli dari Kaggle "PS_20174392719_1491204439457_log.csv" di-rename jadi paysim.csv biar ringkas
RAW_CSV = Path(os.getenv("RAW_CSV", DATA_DIR / "raw" / "paysim.csv"))
PROCESSED_DIR = DATA_DIR / "processed"
SERVING_DIR = PROCESSED_DIR / "serving"          # tabel kecil hasil tiap tahap (sumber load ke PostgreSQL)
FEATURES_PATH = PROCESSED_DIR / "paysim_features"  # data bersih + fitur (Parquet)
MODEL_DIR = Path(os.getenv("MODEL_DIR", PROJECT_DIR / "models"))

# ---------------------------------------------------------------------------
# Parameter analisis (sesuai rancangan di PPT)
# ---------------------------------------------------------------------------
STEP_MAX = int(os.getenv("STEP_MAX", 400))        # ambil step 1-400
TRAIN_END = int(os.getenv("TRAIN_END", 300))      # latih s.d. step 300
VALID_START = int(os.getenv("VALID_START", 251))  # step 251-300 = validasi (pilih model & threshold)
SEED = 42

# Jenis transaksi yang dimodelkan (fraud hanya muncul di dua jenis ini, dicek di EDA)
MODEL_TYPES = ["TRANSFER", "CASH_OUT"]

# Fitur opsional
# - Kolom saldo: dokumentasi PaySim menyebut transaksi fraud dibatalkan,
#   jadi kolom saldo berisiko data leakage. Default: TIDAK dipakai.
USE_BALANCE_FEATURES = os.getenv("USE_BALANCE_FEATURES", "0") == "1"
# - Jam dalam hari: ada di rancangan, tetapi pola jam di PaySim mengandung
#   artefak simulasi (jam sepi hampir semuanya fraud). Bisa dimatikan.
USE_HOUR_FEATURE = os.getenv("USE_HOUR_FEATURE", "1") == "1"

# Ukuran model (kecilkan kalau laptop lambat)
RF_TREES = int(os.getenv("RF_TREES", 60))
GBT_ITER = int(os.getenv("GBT_ITER", 60))
# Proporsi transaksi normal di data latih yang dipakai (1.0 = semua; 0.3 = undersampling 30%)
TRAIN_NEG_FRACTION = float(os.getenv("TRAIN_NEG_FRACTION", 1.0))

# ---------------------------------------------------------------------------
# Hasil tuning (ditulis oleh scripts/tune_model.py, dibaca oleh scripts/fraud_model.py)
# ---------------------------------------------------------------------------
# Kalau file ini belum ada, dipakai DEFAULT_PARAMS = setelan lama sebelum tuning.
MODEL_PARAMS_PATH = Path(os.getenv("MODEL_PARAMS_PATH", Path(__file__).resolve().parent / "model_params.json"))
DEFAULT_PARAMS = {
    # Aturan memilih threshold di data validasi: "f1", "f0.5", atau "precision:0.30"
    "threshold_rule": "f1",
    "gbt": {
        "class_weight": "full",   # "none" | "sqrt" | "full"
        "neg_fraction": 1.0,      # proporsi transaksi normal yang dipakai (undersampling data latih)
        "maxDepth": 5,
        "maxIter": GBT_ITER,
        "stepSize": 0.1,
        "minInstancesPerNode": 1,
    },
}


def load_model_params():
    """Gabungkan DEFAULT_PARAMS dengan isi model_params.json (kalau ada)."""
    params = {**DEFAULT_PARAMS, "gbt": dict(DEFAULT_PARAMS["gbt"])}
    if MODEL_PARAMS_PATH.exists():
        saved = json.loads(MODEL_PARAMS_PATH.read_text(encoding="utf-8"))
        params["threshold_rule"] = saved.get("threshold_rule", params["threshold_rule"])
        params["gbt"].update(saved.get("gbt", {}))
        print(f">> [PARAM] Memakai hasil tuning: {MODEL_PARAMS_PATH.name}")
    else:
        print(">> [PARAM] model_params.json belum ada, memakai setelan awal (tanpa tuning)")
    return params

# ---------------------------------------------------------------------------
# PostgreSQL (tahap Load)
# ---------------------------------------------------------------------------
# Di dalam jaringan Docker: target-postgres:5432. Dari laptop: localhost:5433.
PG_HOST = os.getenv("PG_HOST", "target-postgres")
PG_PORT = int(os.getenv("PG_PORT", 5432))
PG_DB = os.getenv("PG_DB", "fraud_warehouse")
PG_USER = os.getenv("PG_USER", "de_user")
PG_PASSWORD = os.getenv("PG_PASSWORD", "")  # diisi dari etl-batch/.env

# ---------------------------------------------------------------------------
# Spark
# ---------------------------------------------------------------------------
SPARK_DRIVER_MEMORY = os.getenv("SPARK_DRIVER_MEMORY", "3g")
SPARK_SHUFFLE_PARTITIONS = os.getenv("SPARK_SHUFFLE_PARTITIONS", "16")


def get_spark(app_name: str):
    """Membuat SparkSession mode lokal (default 2 core, sama seperti ETS)."""
    from pyspark.sql import SparkSession

    spark = (
        SparkSession.builder.appName(app_name)
        .master(os.getenv("SPARK_MASTER", "local[2]"))
        .config("spark.driver.memory", SPARK_DRIVER_MEMORY)
        .config("spark.sql.shuffle.partitions", SPARK_SHUFFLE_PARTITIONS)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def ensure_dirs():
    for d in (PROCESSED_DIR, SERVING_DIR, MODEL_DIR):
        d.mkdir(parents=True, exist_ok=True)


def save_serving(pdf, name: str):
    """Simpan tabel kecil (pandas) ke data/processed/serving/<name>.parquet."""
    ensure_dirs()
    path = SERVING_DIR / f"{name}.parquet"
    pdf.to_parquet(path, index=False)
    print(f">> [SIMPAN] {path.name} ({len(pdf):,} baris)")
    return path
