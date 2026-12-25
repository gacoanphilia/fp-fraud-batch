# Deteksi Fraud Transaksi Mobile Money dengan Batch Processing

**FINAL PROJECT ANALISIS BIG DATA**
**Program Studi**: S-1 Sains Data
**Semester**: Gasal 2026/2027

**Dosen Pengampu**: Dr. Muhammad Ahsan, S.Si., M.Si.

**Anggota Kelompok**

| No | Nama | NRP |
|----|------|-----|
| 1 | Dewa Putra Yuda | 5052241012 |
| 2 | Shafa Agnia Ramadhani | 5052241029 |
| 3 | Najwa Aulia | 5052241035 |

**Dashboard online**: https://fraud-detection-bigdata2026-dscits.streamlit.app

## Tujuan Proyek

Proyek ini mengolah 6,36 juta transaksi mobile money (PaySim) dengan pipeline batch untuk menjawab tiga pertanyaan:

1. Bagaimana karakteristik transaksi fraud dibandingkan transaksi normal?
2. Bagaimana membangun model deteksi fraud pada data transaksi berskala besar?
3. Bagaimana menyajikan hasil deteksi agar mudah dipantau analis?

### Temuan Utama

1. **Fraud sangat jarang dan terpusat.** Hanya 8.213 dari 6.362.620 transaksi (0,129%) yang fraud, semuanya pada TRANSFER dan CASH_OUT.
2. **Polanya berbeda dari transaksi normal.** Median nominal fraud 441.423, sedangkan transaksi normal 74.678. Pada data pemodelan, 63,2% fraud menuju akun yang belum pernah menerima dana, dibanding 15,1% pada transaksi normal.
3. **Alarm palsu turun tajam setelah tuning.** Gradient-Boosted Trees (GBT) menjadi model terbaik. Alarm palsunya di data uji turun dari 1.795 menjadi 43 dan precision naik dari 17,2% menjadi 87,8%. Sebagai gantinya, fraud yang tertangkap turun dari 373 menjadi 310 dari 1.076.
4. **Pemeriksaan bisa difokuskan.** Tingkat risiko Tinggi dan Sedang hanya mencakup 0,50% transaksi uji (3.769), tetapi memuat 49,9% fraud (537).

### Hasil Model

Data uji: step 301–400, 748.992 transaksi, 1.076 di antaranya fraud.

| Model | PR-AUC | ROC-AUC | Precision | Recall | Fraud tertangkap | Alarm palsu |
|---|---|---|---|---|---|---|
| **GBT, setelah tuning** | **0,379** | 0,936 | 87,8% | 28,8% | 310 | 43 |
| GBT, sebelum tuning | 0,329 | 0,934 | 17,2% | 34,7% | 373 | 1.795 |
| Random Forest | 0,237 | 0,934 | 12,9% | 23,3% | 251 | 1.697 |
| Logistic Regression | 0,208 | 0,866 | 40,5% | 19,3% | 208 | 306 |
| Aturan lama `isFlaggedFraud` | 0,002 | 0,500 | 100% | 0,1% | 1 | 0 |

PR-AUC dipakai sebagai metrik utama karena kelasnya sangat timpang. Tebakan acak hanya mencapai 0,0014. Model, hyperparameter, dan threshold dipilih dari data validasi (step 251–300), bukan data uji. Threshold GBT yang terpilih adalah 0,900 dengan aturan F0.5, yang lebih mengutamakan precision.

Angka di tabel berasal dari run pipeline 25 Desember 2026, sama dengan yang tampil di dashboard. Hasil GBT bisa bergeser antar-run karena undersampling mengikuti pembagian partisi Spark. Contohnya, run di notebook `03_tuning_model.ipynb` memakai setelan yang sama dan mendapat PR-AUC 0,423.

### Keterbatasan

- PaySim adalah data simulasi. Sebagian pola jam merupakan artefak simulator, sehingga hasilnya belum tentu berlaku pada transaksi nyata.
- Sekitar 71% fraud di data uji (766 dari 1.076) masih lolos pada threshold yang dipakai. Karena itu model berperan sebagai alat bantu prioritas analis, bukan pemblokir otomatis.
- Selisih antar-percobaan tuning di data validasi kecil (PR-AUC 0,374 s.d. 0,390), jadi kenaikan di data uji perlu dibaca dengan hati-hati.

## Arsitektur

```
paysim.csv ─► PySpark ─────────► Spark MLlib ─────► PostgreSQL ─────► Streamlit
              validasi, EDA,     LR, RF, GBT,       fraud_warehouse   dashboard
              dan fitur          skor risiko
└──────────────── dijalankan berurutan oleh Airflow ───────────────┘
```

Semua layanan berjalan di Docker. Dashboard versi online berjalan di Streamlit Community Cloud dan membaca salinan database di [Neon](https://neon.com) (PostgreSQL di cloud). Salinan ini tidak tersinkron otomatis, jadi perlu dimuat ulang setiap kali hasil pipeline berubah.

Rincian task, tabel, dan pengaturannya ada di [`etl-batch/README.md`](etl-batch/README.md), sedangkan isi tiap halaman dashboard ada di [`app/streamlit/README.md`](app/streamlit/README.md).

## Sumber Data

- **Dataset:** Synthetic Financial Datasets for Fraud Detection (PaySim), Kaggle. https://www.kaggle.com/datasets/ealaxi/paysim1
- **Sitasi:** E. A. Lopez-Rojas, A. Elmir, and S. Axelsson. PaySim: A Financial Mobile Money Simulator for Fraud Detection. In The 28th European Modeling and Simulation Symposium (EMSS), Larnaca, Cyprus, 2016.
- **Berkas:** `paysim.csv` (6.362.620 baris, 11 kolom, 743 jam). File ini tidak disimpan di repositori karena ukurannya besar (sekitar 470 MB), jadi perlu diunduh sendiri. Langkah unduhnya ada di bagian Cara Menjalankan, langkah 2.

## Tautan Notebook

| Notebook | Isi |
|---|---|
| [`01_data_understanding.ipynb`](notebooks/01_data_understanding.ipynb) | EDA seluruh data: jenis transaksi, nominal, pola waktu, saldo |
| [`02_data_preparation.ipynb`](notebooks/02_data_preparation.ipynb) | Validasi, fitur (window function), pembagian data berdasarkan waktu |
| [`03_tuning_model.ipynb`](notebooks/03_tuning_model.ipynb) | Tuning untuk menurunkan alarm palsu, sebelum dan sesudah |

## Cara Menjalankan

Prasyarat: Docker Desktop dengan RAM minimal 8 GB.

1. **Clone repositori ini:**
```bash
git clone https://github.com/gacoanphilia/fp-fraud-batch.git
cd fp-fraud-batch
```

2. **Siapkan dataset.** Data tidak ada di repositori. Unduh dari [halaman PaySim di Kaggle](https://www.kaggle.com/datasets/ealaxi/paysim1) (perlu akun Kaggle gratis), lalu klik **Download**. Hasilnya berupa arsip `.zip`: ekstrak, ganti nama berkasnya menjadi `paysim.csv`, dan letakkan di `etl-batch/data/raw/`. Di Windows, lokasinya menjadi `D:\...\fp-fraud-batch\etl-batch\data\raw\paysim.csv`.

   Cek cepat: file harus berisi 6.362.620 baris data dan 11 kolom (ditambah satu baris header). Jika nama atau lokasinya salah, task `run_pyspark_extract_transform` gagal dengan pesan `CSV tidak ditemukan`.

3. **Isi password.** Salin contoh konfigurasi, lalu isi keempat nilainya di `.env`:
```bash
cd etl-batch
cp .env.example .env
```

4. **Nyalakan semua layanan** (build pertama mengunduh sekitar 1 GB):
```bash
docker compose up -d --build
```

5. **Jalankan pipeline.** Buka http://localhost:8081, masuk sebagai `admin`, lalu aktifkan DAG `paysim_fraud_batch_pipeline`. Run pertama langsung berjalan. Tunggu sampai keenam task hijau.

6. **Buka dashboard** di http://localhost:8501.

## Struktur Direktori

```
fp-fraud-batch/
├── README.md                 # file ini
├── LICENSE                   # MIT, untuk kode dan notebook
├── notebooks/                # EDA, persiapan data, dan tuning
├── etl-batch/                # pipeline batch
│   ├── dags/                 # DAG Airflow
│   ├── scripts/              # ETL, modeling, tuning, dan load
│   ├── sql/                  # skema warehouse, upsert, dan cek hasil
│   ├── docker/               # image Airflow + PySpark
│   ├── data/                 # dataset dan hasil olahan (tidak di-push)
│   └── docker-compose.yml    # semua layanan, termasuk dashboard
└── app/streamlit/            # dashboard
```

## Lisensi

- **Kode dan notebook** berlisensi MIT (lihat `LICENSE`).
- **Data** berasal dari Kaggle dan mengikuti ketentuan di halaman dataset. Lisensi MIT tidak berlaku untuk data ini.
- **Font** Plus Jakarta Sans di `app/streamlit/static/` berlisensi SIL OFL (lihat `LISENSI-FONT.txt`).

## Deklarasi Penggunaan AI

- **Alat AI:** Claude (Anthropic)
- **Tujuan penggunaan:** membantu menyusun kode pipeline, notebook, dan dashboard, menelusuri galat, serta menyunting teks README.
- **Bagian yang dibantu:** `etl-batch/`, `app/streamlit/`, `notebooks/`, dan README.
- **Verifikasi oleh tim:** pipeline, notebook tuning, dan dashboard dijalankan di laptop tim dengan dataset lengkap, lalu angka hasil model dicocokkan dengan outputnya. Tim bertanggung jawab atas seluruh kode, analisis, visualisasi, dan kesimpulan yang dikumpulkan.

*Repositori ini disusun sebagai pemenuhan final project mata kuliah Analisis Big Data (S-1 Sains Data, Semester Gasal 2026/2027).*
