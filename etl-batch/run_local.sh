#!/usr/bin/env bash
# ==============================================================================
# MENJALANKAN PIPELINE TANPA DOCKER/AIRFLOW (urutan sama dengan DAG)
# ==============================================================================
# Prasyarat: Java 17, Python 3.10-3.12, `pip install -r requirements-local.txt`.
# Tahap load & upsert butuh PostgreSQL (database fraud_warehouse + psql);
# lewati dengan:  SKIP_LOAD=1 ./run_local.sh   (hasil tetap tersimpan sebagai Parquet)
set -euo pipefail
cd "$(dirname "$0")"
export PG_HOST="${PG_HOST:-localhost}" PG_PORT="${PG_PORT:-5433}"
echo ">> 1/4 Extract & Transform (PySpark)";      python scripts/spark_paysim_etl.py
echo ">> 2/4 Modeling & Scoring (Spark MLlib)";    python scripts/fraud_model.py
if [ "${SKIP_LOAD:-0}" != "1" ]; then
  echo ">> 3/4 Load ke tabel staging";             python scripts/load_to_staging.py
  echo ">> 4/4 Upsert staging -> warehouse"
  export PGPASSWORD="${PG_PASSWORD:?Isi PG_PASSWORD dulu, mis. export PG_PASSWORD=...}"
  psql -h "$PG_HOST" -p "$PG_PORT" -U "${PG_USER:-de_user}" -d "${PG_DB:-fraud_warehouse}" -v ON_ERROR_STOP=1 -q -f sql/init_fraud.sql
  psql -h "$PG_HOST" -p "$PG_PORT" -U "${PG_USER:-de_user}" -d "${PG_DB:-fraud_warehouse}" -v ON_ERROR_STOP=1 -q -f sql/upsert_warehouse.sql
else
  echo ">> 3-4/4 Load & upsert dilewati (hasil ada di data/processed/serving/*.parquet)"
fi
echo ">> Selesai."
