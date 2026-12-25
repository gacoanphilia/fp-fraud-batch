# ==============================================================================
# PIPELINE DAG AIRFLOW: PAYSIM FRAUD DETECTION - BATCH ETL + MODELING
# ==============================================================================

import os
from datetime import datetime, timedelta

from airflow import DAG, settings
from airflow.models import Connection
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator
from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator

# ID koneksi yang dipakai oleh semua task SQL di bawah
POSTGRES_CONN_ID = 'postgres_fraud_conn'
SCRIPTS = '/opt/airflow/scripts'

default_args = {
    'owner': 'fraud_analytics_team',
    'depends_on_past': False,
    'start_date': datetime(2026, 12, 1),
    'retries': 1,
    'retry_delay': timedelta(minutes=1),
}


def register_postgres_connection():
    """Mendaftarkan (atau memperbarui) koneksi ke database target langsung dari kode."""
    session = settings.Session()
    try:
        conn = session.query(Connection).filter(Connection.conn_id == POSTGRES_CONN_ID).first()
        if conn is None:
            conn = Connection(conn_id=POSTGRES_CONN_ID)
            session.add(conn)
        conn.conn_type = 'postgres'
        conn.host = 'target-postgres'       # nama service di docker-compose, BUKAN localhost
        conn.schema = 'fraud_warehouse'     # untuk tipe Postgres, "schema" = nama database
        conn.login = 'de_user'
        conn.set_password(os.environ['PG_PASSWORD'])  # dari etl-batch/.env lewat docker-compose
        conn.port = 5432                    # port di dalam jaringan Docker (bukan 5433)
        session.commit()
        print(f">> Koneksi '{POSTGRES_CONN_ID}' berhasil didaftarkan.")
    finally:
        session.close()


with DAG(
    dag_id='paysim_fraud_batch_pipeline',
    default_args=default_args,
    description='Pipeline Batch ETL + Model Deteksi Fraud (PaySim)',
    # Data PaySim bersifat HISTORIS (satu file CSV), jadi cukup dijalankan sekali:
    # begitu DAG diaktifkan, satu run langsung berjalan. Trigger manual hanya untuk mengulang.
    schedule_interval='@once',
    catchup=False,
    # Hanya 1 run aktif dalam satu waktu supaya tabel staging tidak ditulis dua run sekaligus.
    max_active_runs=1,
    # Folder tempat file .sql dibaca oleh SQLExecuteQueryOperator
    template_searchpath=['/opt/airflow/sql'],
    tags=['paysim', 'fraud', 'pyspark', 'mllib', 'postgres']
) as dag:

    # TASK 1: DAFTARKAN KONEKSI DATABASE
    task_register_conn = PythonOperator(
        task_id='register_postgres_connection',
        python_callable=register_postgres_connection
    )

    # TASK 2: PASTIKAN TABEL & VIEW WAREHOUSE ADA (isi = sql/init_fraud.sql)
    task_create_tables = SQLExecuteQueryOperator(
        task_id='create_warehouse_tables',
        conn_id=POSTGRES_CONN_ID,
        sql='init_fraud.sql'
    )

    # TASK 3: PYSPARK EXTRACT + TRANSFORM
    # Baca CSV mentah -> validasi -> EDA (groupBy) -> fitur (window function) -> Parquet
    task_pyspark_etl = BashOperator(
        task_id='run_pyspark_extract_transform',
        bash_command=f'python {SCRIPTS}/spark_paysim_etl.py',
        execution_timeout=timedelta(hours=1)
    )

    # TASK 4: MODELING & SCORING (Spark MLlib)
    # Split waktu -> tangani imbalance -> LR, RF, GBT -> pilih terbaik -> skor data uji
    task_model = BashOperator(
        task_id='run_model_training_scoring',
        bash_command=f'python {SCRIPTS}/fraud_model.py',
        execution_timeout=timedelta(hours=1)
    )

    # TASK 5: LOAD SEMUA HASIL KE TABEL STAGING (staging_*)
    task_load_staging = BashOperator(
        task_id='load_to_staging',
        bash_command=f'python {SCRIPTS}/load_to_staging.py'
    )

    # TASK 6: UPSERT STAGING -> TABEL WAREHOUSE (isi = sql/upsert_warehouse.sql)
    task_upsert = SQLExecuteQueryOperator(
        task_id='upsert_warehouse',
        conn_id=POSTGRES_CONN_ID,
        sql='upsert_warehouse.sql'
    )

    # Urutan: koneksi -> tabel -> PySpark ETL -> model -> staging -> upsert
    (task_register_conn >> task_create_tables >> task_pyspark_etl >> task_model
     >> task_load_staging >> task_upsert)
