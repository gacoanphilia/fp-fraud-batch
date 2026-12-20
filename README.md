# Deteksi Fraud Transaksi Mobile Money

## Analisis Pola Transaksi dan Identifikasi Aktivitas Fraud Menggunakan PySpark

Final Project Analisis Big Data. Proyek ini mengolah 6,36 juta transaksi mobile money sintetis (PaySim) dengan
**batch processing** untuk menemukan pola transaksi fraud dan membangun model deteksi fraud.

## Core Idea

Data transaksi historis diproses sekaligus oleh pipeline batch (Airflow + PySpark + Spark MLlib), lalu hasilnya
(transaksi bersekor risiko, metrik model, dan ringkasan EDA) disimpan di data warehouse PostgreSQL.

> Versi ini berisi tahap **ETL batch**. Dashboard Streamlit adalah tahap berikutnya.

## Project Objective

- Mengidentifikasi karakteristik dan pola transaksi fraud dibanding transaksi normal
- Menerapkan batch processing dengan PySpark untuk mengolah data transaksi berskala besar
- Membangun dan mengevaluasi model machine learning untuk mendeteksi transaksi yang berpotensi fraud

## Project Structure

- `notebooks/` - Notebook analisis (01 data understanding, 02 data preparation)
- `etl-batch/` - Pipeline batch
  - `dags/` - DAG Airflow
  - `scripts/` - Extract & transform (PySpark), modeling (Spark MLlib), load
  - `sql/` - Skema warehouse, upsert, dan query cek hasil
  - `docker/` - Dockerfile image Airflow + PySpark
  - `data/` - Dataset mentah (`raw/`) dan hasil olahan (`processed/`)

Cara menjalankan: lihat [`etl-batch/README.md`](etl-batch/README.md).

## Dataset

Synthetic Financial Datasets for Fraud Detection (PaySim) — <https://www.kaggle.com/datasets/ealaxi/paysim1>
(Lopez-Rojas, Elmir & Axelsson, 2016).
