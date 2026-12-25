# ETL Batch — PaySim Fraud Detection

```
data/raw/paysim.csv ─► PySpark (extract + transform) ─► Spark MLlib (model + scoring)
                                                                    │
           tabel warehouse ◄── upsert (SQL) ◄── tabel staging_* ◄───┘
           (PostgreSQL: fraud_warehouse)
   semua langkah dijalankan berurutan oleh Apache Airflow (DAG paysim_fraud_batch_pipeline)
```

## Struktur folder

```
etl-batch/
├── dags/
│   └── fraud_pipeline_dag.py      DAG Airflow (6 task)
├── data/
│   ├── raw/                       ← taruh paysim.csv di sini
│   └── processed/                 hasil Spark (Parquet) + serving/ (tabel kecil hasil tiap tahap)
├── docker/
│   ├── Dockerfile                 Airflow 2.8.1 + Java 17 + PySpark + library ML
│   └── requirements.txt
├── logs/                          log Airflow
├── models/                        model terbaik (Spark ML pipeline)
├── scripts/
│   ├── config.py                  pengaturan bersama
│   ├── spark_paysim_etl.py        EXTRACT + TRANSFORM (PySpark)
│   ├── fraud_model.py             MODELING + SCORING (Spark MLlib)
│   └── load_to_staging.py         LOAD hasil → tabel staging_*
├── sql/
│   ├── init_fraud.sql             tabel & view warehouse
│   ├── upsert_warehouse.sql       staging_* → tabel warehouse (INSERT ... ON CONFLICT)
│   └── cek_hasil.sql              query untuk mengecek hasil setelah DAG selesai
├── docker-compose.yml
├── run_local.sh                   alternatif tanpa Docker
└── requirements-local.txt
```

## Menjalankan dengan Docker

Prasyarat: Docker Desktop menyala, dengan **RAM minimal 8 GB** (Settings → Resources).

> Semua perintah `docker compose` dijalankan **dari dalam folder `etl-batch/`**. Kalau dijalankan dari folder lain,
> Docker bisa memakai file compose milik project lain.

1. Unduh dataset dari <https://www.kaggle.com/datasets/ealaxi/paysim1>, ekstrak, **rename** file
   `PS_20174392719_1491204439457_log.csv` menjadi **`paysim.csv`**, lalu taruh di `etl-batch/data/raw/paysim.csv`.
2. Masuk ke folder `etl-batch`, salin `.env.example` menjadi `.env`, lalu isi password-nya (huruf dan angka saja).
   File `.env` tidak ikut di-push. Setelah itu nyalakan container:
   ```bash
   cd etl-batch
   cp .env.example .env
   docker compose up -d --build --remove-orphans
   ```
   Build pertama butuh beberapa menit (unduhan ±1 GB). Cek dengan `docker compose ps`: harus ada
   `fp-target-postgres`, `fp-airflow-meta-db`, `fp-airflow-webserver`, `fp-airflow-scheduler` berstatus running
   (`airflow-init` selesai lalu berhenti, itu normal).
3. Buka Airflow di **http://localhost:8081** (user `admin`, password = `AIRFLOW_ADMIN_PASSWORD` di `.env`).
4. Klik DAG **`paysim_fraud_batch_pipeline`**, aktifkan toggle-nya, lalu klik **▶ Trigger DAG**.
5. Tunggu keenam task hijau (±5–10 menit).
6. Cek hasil di database:
   ```bash
   # CMD
   docker exec -i fp-target-postgres psql -U de_user -d fraud_warehouse < sql\cek_hasil.sql
   # PowerShell
   Get-Content sql\cek_hasil.sql | docker exec -i fp-target-postgres psql -U de_user -d fraud_warehouse
   ```
   Hasilnya: jumlah baris tabel utama, kualitas data, perbandingan model, jumlah transaksi per tingkat risiko,
   dan 10 transaksi dengan skor fraud tertinggi.

Akses database dari DBeaver: host `localhost`, port `5433`, database `fraud_warehouse`, user `de_user`, password = `PG_PASSWORD` di `.env`.

```bash
docker compose logs -f airflow-scheduler   # melihat log saat task berjalan
docker compose down                        # mematikan (data warehouse tetap tersimpan)
docker compose down -v                     # mematikan + menghapus database (hati-hati)
```

## Task di DAG

| No | Task | Isi |
|---|---|---|
| 1 | `register_postgres_connection` | Mendaftarkan koneksi `postgres_fraud_conn` ke `target-postgres` |
| 2 | `create_warehouse_tables` | Menjalankan `sql/init_fraud.sql` (tabel & view, aman diulang) |
| 3 | `run_pyspark_extract_transform` | `spark_paysim_etl.py`: baca CSV, validasi, EDA (groupBy), filter step 1–400 & TRANSFER/CASH_OUT, fitur (window function) |
| 4 | `run_model_training_scoring` | `fraud_model.py`: split waktu, class weight, LR · RF · GBT, pilih terbaik, skor data uji |
| 5 | `load_to_staging` | `load_to_staging.py`: semua hasil → tabel `staging_*` |
| 6 | `upsert_warehouse` | `sql/upsert_warehouse.sql`: `staging_*` → tabel warehouse dengan `ON CONFLICT` |

## Output: tabel di `fraud_warehouse`

| Tabel / view | Kunci | Isi |
|---|---|---|
| `trx_scored` | `tx_id` | transaksi data uji (step 301–400) + `fraud_prob`, `pred_fraud`, `risk_label` (Tinggi/Sedang/Rendah) |
| `v_fraud_alert` (view) | | transaksi yang diprediksi fraud, urut skor tertinggi |
| `v_risk_summary` (view) | | jumlah transaksi & fraud per tingkat risiko |
| `hourly_summary` | `step` | transaksi, fraud, nominal per jam (743 step) |
| `model_metrics` | `task, model` | metrik model (PR-AUC, ROC-AUC, recall, precision, F1, threshold) |
| `confusion_matrix`, `threshold_table`, `pr_curve`, `feature_importance` | | detail evaluasi model |
| `data_quality`, `eda_*` | | hasil validasi & EDA |

Selain itu model terbaik disimpan di `models/model_fraud`.

## Pengaturan

Ubah di bagian `environment` pada `docker-compose.yml`:

| Variabel | Default | Fungsi |
|---|---|---|
| `SPARK_DRIVER_MEMORY` | 3g | memori Spark |
| `RF_TREES`, `GBT_ITER` | 60 | ukuran model; kecilkan (mis. 30) kalau laptop berat |
| `USE_BALANCE_FEATURES` | 0 | 1 = ikut pakai fitur selisih saldo (skenario pembanding) |
| `STEP_MAX`, `TRAIN_END`, `VALID_START` | 400, 300, 251 | batas step data, akhir data latih, awal validasi |
| `USE_HOUR_FEATURE` | 1 | 0 = tanpa fitur jam |

## Menjalankan tanpa Docker

Prasyarat: Java 17, Python 3.10–3.12.

```bash
pip install -r requirements-local.txt
SKIP_LOAD=1 ./run_local.sh          # tanpa PostgreSQL; hasil tersimpan sebagai Parquet
```

Dengan PostgreSQL lokal (database `fraud_warehouse`, user `de_user`): `./run_local.sh` saja.

## Perbedaan dengan ETS

| | ETS (US Accidents) | FP (PaySim) |
|---|---|---|
| Jadwal DAG | `@hourly` | `@once` (data historis, cukup sekali) |
| Transform | 1 script PySpark | 1 script PySpark + tahap modeling (Spark MLlib) |
| Load | Spark JDBC → staging | psycopg2 `COPY` → staging (tanpa unduh driver JDBC) |
| Staging → warehouse | `INSERT … ON CONFLICT` di DAG | sama, isinya di `sql/upsert_warehouse.sql` |

## Catatan metodologi

- **Kolom saldo tidak dipakai di model utama**: dokumentasi PaySim menyebut transaksi fraud yang terdeteksi dibatalkan,
  jadi saldonya tidak bisa diandalkan (risiko data leakage). `isFlaggedFraud` dipakai sebagai baseline aturan, bukan fitur.
- **Split berdasarkan waktu**: latih step 1–250, validasi 251–300 (pilih model & threshold), uji 301–400.
  Class weight dihitung dari data latih saja.
- **Fitur jam** mengandung artefak simulasi (jam sepi hampir semuanya fraud). Bisa dibandingkan dengan `USE_HOUR_FEATURE=0`.
- **Tidak ada forecast volume**: jumlah fraud per jam hampir konstan dan tidak berkorelasi dengan volume
  (korelasi ±0,04), jadi meramal volume tidak membantu deteksi fraud.

## Hasil uji coba pengembangan

Pipeline dijalankan dengan Airflow 2.11 + PostgreSQL 16 + Spark lokal 2 core (tanpa Docker).
Data uji: 748.992 transaksi, 1.076 fraud.

| Model | PR-AUC | ROC-AUC | Recall | Precision |
|---|---|---|---|---|
| Logistic Regression | 0,208 | 0,866 | 23,6% | 23,0% |
| Random Forest | 0,237 | 0,934 | 31,5% | 12,6% |
| **Gradient-Boosted Trees** | **0,329** | 0,934 | 34,7% | 17,2% |
| Aturan isFlaggedFraud | 0,002 | 0,500 | 0,1% | 100% |

PR-AUC model acak ≈ 0,0014.

## Troubleshooting

| Masalah | Solusi |
|---|---|
| `unable to prepare context` / `path ... not found` | Pastikan terminal berada di folder `etl-batch` dan memakai `docker-compose.yml` versi ini |
| Muncul container project lain (mis. mongodb) | Perintah dijalankan dari folder yang salah. `cd etl-batch` lalu ulangi |
| Task Spark gagal `OutOfMemoryError` / container mati | Naikkan RAM Docker ke 8 GB+, atau `SPARK_DRIVER_MEMORY=2g`, `RF_TREES=30`, `GBT_ITER=30` |
| `FileNotFoundError: CSV tidak ditemukan` | Cek nama & lokasi file: `etl-batch/data/raw/paysim.csv` |
| `database "fraud_warehouse" does not exist` | Bentrok dengan volume lama: `docker compose down -v` lalu `docker compose up -d --build` |
| Permission denied di `logs/` atau `data/` (Linux) | `sudo chown -R 50000:0 logs data models` |
| Port 5433/8081 sudah dipakai | Ubah sisi kiri `ports` di `docker-compose.yml` |
| Ingin mengulang dari nol | `docker compose down -v` lalu `docker compose up -d --build`, lalu trigger DAG lagi |
