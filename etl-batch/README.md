# Pipeline Batch: Panduan Teknis

Dokumen ini menjelaskan cara kerja, pengaturan, dan perawatan pipeline. Gambaran proyek, hasil model, dan langkah
menjalankan pertama kali ada di [README utama](../README.md).

> Semua perintah di bawah dijalankan **dari folder `etl-batch/`**.

## Data mentah

Pipeline membaca satu berkas `data/raw/paysim.csv`. Berkas ini tidak ada di repositori (diabaikan oleh `.gitignore`) dan harus diunduh manual dari [Kaggle PaySim](https://www.kaggle.com/datasets/ealaxi/paysim1). Langkahnya ada di [README utama](../README.md#cara-menjalankan), langkah 2.

Letakkan di `etl-batch/data/raw/paysim.csv`. Folder `data/raw/` sudah ada dan hanya berisi `.gitkeep`, jadi cukup menaruh berkasnya di sana. Setelah itu jangan dibuka dan disimpan ulang dengan Excel, karena Excel bisa mengubah format angka dan tanggal.

## Layanan Docker

| Container | Fungsi | Alamat dari laptop |
|---|---|---|
| `fp-target-postgres` | Data warehouse `fraud_warehouse` | `localhost:5433`, user `de_user`, password `PG_PASSWORD` |
| `fp-airflow-meta-db` | Database internal Airflow | - |
| `fp-airflow-init` | Menyiapkan Airflow lalu berhenti (normal) | - |
| `fp-airflow-webserver` | Web Airflow | http://localhost:8081, user `admin`, password `AIRFLOW_ADMIN_PASSWORD` |
| `fp-airflow-scheduler` | Menjalankan task, termasuk Spark | - |
| `fp-streamlit` | Dashboard | http://localhost:8501 |

Semua password dibaca dari `.env` (contohnya di `.env.example`). Port hanya bisa dibuka dari laptop itu sendiri.

## Task di DAG

| No | Task | Isi |
|---|---|---|
| 1 | `register_postgres_connection` | Mendaftarkan koneksi `postgres_fraud_conn` ke `target-postgres` |
| 2 | `create_warehouse_tables` | `sql/init_fraud.sql`: tabel dan view, aman diulang |
| 3 | `run_pyspark_extract_transform` | `spark_paysim_etl.py`: baca CSV, validasi, EDA, filter, dan fitur |
| 4 | `run_model_training_scoring` | `fraud_model.py`: latih LR, RF, GBT, pilih yang terbaik, beri skor data uji |
| 5 | `load_to_staging` | `load_to_staging.py`: semua hasil ke tabel `staging_*` |
| 6 | `upsert_warehouse` | `sql/upsert_warehouse.sql`: `staging_*` ke tabel warehouse dengan `ON CONFLICT` |

Jadwalnya `@once`: run pertama langsung berjalan begitu DAG diaktifkan. Tombol **Trigger DAG** hanya untuk mengulang.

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

Model terbaik disimpan di `models/model_fraud`.

## Keputusan Pemodelan

- **Pembagian data berdasarkan waktu:** latih step 1–250, validasi 251–300, uji 301–400. Step di atas 400 tidak dipakai
  karena volume transaksi normal turun drastis.
- **Kolom saldo tidak dipakai.** Dokumentasi PaySim menyebut transaksi fraud dibatalkan, jadi saldonya berisiko
  membocorkan label.
- **Imbalance hanya ditangani di data latih.** LR dan RF memakai class weight. GBT memakai undersampling 10% transaksi
  normal, hasil tuning.
- **Fitur jam** mengandung artefak simulasi. Bandingkan dengan `USE_HOUR_FEATURE=0` kalau perlu.
- **Tingkat risiko:** Tinggi = skor ≥ threshold, Sedang = skor ≥ setengah threshold, sisanya Rendah.

## Tuning

`scripts/tune_model.py` membandingkan 4 cara menangani imbalance, 7 kombinasi hyperparameter GBT, dan 4 aturan threshold,
hanya dengan data latih dan validasi. Pilihannya disimpan di `scripts/model_params.json`, lalu dibaca `fraud_model.py`.

Tuning tidak termasuk DAG karena cukup sekali. Cara termudah mengulangnya adalah lewat `notebooks/03_tuning_model.ipynb`
(sekitar 30 menit di laptop). Setelah itu muat hasilnya ke database:

```bash
docker compose exec airflow-scheduler airflow tasks clear paysim_fraud_batch_pipeline -t load_to_staging -d -y
```

## Pengaturan

Ubah di bagian `environment` pada `docker-compose.yml`, lalu jalankan `docker compose up -d`:

| Variabel | Default | Fungsi |
|---|---|---|
| `SPARK_DRIVER_MEMORY` | 3g | Memori Spark |
| `RF_TREES` | 60 | Jumlah pohon Random Forest |
| `STEP_MAX`, `TRAIN_END`, `VALID_START` | 400, 300, 251 | Batas data, akhir data latih + validasi, awal validasi |
| `USE_HOUR_FEATURE` | 1 | 0 = tanpa fitur jam |
| `USE_BALANCE_FEATURES` | 0 | 1 = ikut memakai selisih saldo (hanya untuk pembanding) |

Setelan GBT dan aturan threshold diubah di `scripts/model_params.json`.

## Perintah yang Sering Dipakai

```bash
docker compose ps                          # status container
docker compose logs -f airflow-scheduler   # log saat task berjalan
docker compose restart streamlit           # muat ulang dashboard
docker compose down                        # matikan, data warehouse tetap tersimpan
docker compose down -v                     # matikan dan HAPUS database
```

Memeriksa hasil di database:

```powershell
# PowerShell
Get-Content sql\cek_hasil.sql | docker exec -i fp-target-postgres psql -U de_user -d fraud_warehouse
```
```bash
# CMD, macOS, atau Linux
docker exec -i fp-target-postgres psql -U de_user -d fraud_warehouse < sql/cek_hasil.sql
```

## Menjalankan tanpa Docker

Prasyarat: Java 17 dan Python 3.10–3.12. Di Windows, jalankan lewat Git Bash. Spark juga butuh `winutils.exe` dan
`hadoop.dll` di `C:\hadoop\bin`, dengan `HADOOP_HOME=C:\hadoop`.

```bash
pip install -r requirements-local.txt
SKIP_LOAD=1 ./run_local.sh                 # hasil tersimpan sebagai Parquet di data/processed/serving/
PG_PASSWORD=isi_dari_env ./run_local.sh    # ikut dimuat ke PostgreSQL di localhost:5433 (butuh psql)
```

## Troubleshooting

| Masalah | Solusi |
|---|---|
| `Buat etl-batch/.env dulu` | Salin `.env.example` menjadi `.env`, lalu isi semua nilainya |
| `no configuration file provided` atau muncul container project lain | Terminal belum berada di folder `etl-batch` |
| Task Spark gagal `OutOfMemoryError` / container mati | Naikkan RAM Docker ke 8 GB atau lebih, atau pakai `SPARK_DRIVER_MEMORY=2g` dan `RF_TREES=30` |
| `FileNotFoundError: CSV tidak ditemukan` | Pastikan filenya ada di `data/raw/paysim.csv` |
| `password authentication failed` | `PG_PASSWORD` diganti setelah database dibuat. Kembalikan nilai lama, atau mulai ulang dari nol |
| Permission denied di `logs/`, `data/`, atau `models/` (Linux) | `mkdir -p models && sudo chown -R 50000:0 logs data models` |
| Port 5433, 8081, atau 8501 sudah dipakai | Ubah angka port laptop (yang di tengah) pada bagian `ports` di `docker-compose.yml` |
| `No module named 'distutils'` | Jalankan lagi `pip install -r requirements-local.txt` |
| Ingin mengulang dari nol | `docker compose down -v`, lalu `docker compose up -d --build`, lalu aktifkan DAG |
