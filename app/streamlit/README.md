# Dashboard Streamlit — Deteksi Fraud PaySim

Dashboard ini **hanya membaca** tabel hasil pipeline batch di PostgreSQL `fraud_warehouse`.
Isinya baru muncul setelah DAG `paysim_fraud_batch_pipeline` selesai dijalankan minimal sekali.

```
app/streamlit/
├── app.py                 panel kiri (menu, tombol Tampilan & bahasa), kepala halaman, baris filter
├── browser.py             JavaScript kecil: tombol ke atas, tutup menu di HP
├── prefs.py               mengingat bahasa, tampilan (URL + cookie), dan filter (URL)
├── i18n.py                dua bahasa: L("Indonesia", "English") dan kamus teks dari database
├── palettes.py            DAFTAR PALET WARNA (ubah atau tambah palet di sini)
├── theme.py               tema aktif, format angka per bahasa, komponen kartu/tabel, gaya grafik
├── style.css              tata letak untuk Solid dan Kaca; warnanya memakai variabel dari theme.py
├── glass.css              gaya Kaca: hanya warna, blur, dan bayangan (ukuran dan jarak ada di style.css)
├── db.py                  koneksi PostgreSQL + semua query (agregasi di database)
├── views/
│   ├── ringkasan.py       Halaman 1 · Ringkasan Transaksi
│   ├── pola.py            Halaman 2 · Pola Fraud            (Rumusan Masalah 1)
│   ├── model.py           Halaman 3 · Performa Model        (Rumusan Masalah 2)
│   ├── alert.py           Halaman 4 · Transaksi Terindikasi (Rumusan Masalah 3)
│   └── tentang.py         Tentang Kami · rangkuman README, tim, dan alur kerja
├── static/                font Plus Jakarta Sans (lisensi OFL), jadi tampilan sama tanpa internet
├── .streamlit/config.toml pengaturan server
├── Dockerfile
└── requirements.txt
```

## Isi tiap halaman

| Halaman | Pertanyaan yang dijawab | Sumber tabel |
|---|---|---|
| Ringkasan Transaksi | Seberapa besar masalah fraud, kapan paling menonjol, dan seberapa jauh model membantu? | `eda_by_type`, `hourly_summary`, `v_risk_summary`, `model_metrics`, `trx_scored`, `data_quality` |
| Pola Fraud | Apa beda fraud dan normal: jam, nominal, akun tujuan baru, aturan lama | `hourly_summary`, `eda_by_hour`, `eda_amount_bins`, `eda_amount_stats`, `eda_dest_new`, `eda_flagged` |
| Performa Model | Model mana terbaik? Berapa alert palsu untuk tiap fraud yang tertangkap? | `model_metrics`, `trx_scored`, `threshold_table`, `pr_curve`, `feature_importance` |
| Transaksi Terindikasi | Transaksi mana yang diperiksa dulu, dan berapa beban analis per jam? | `trx_scored` |
| Proyek & Tim | Apa tujuan, temuan, dan cara kerja proyek ini? | `eda_by_type`, `model_metrics`, `v_risk_summary` |

Penanda di pojok kartu (`Seluruh data` / `Data uji`) menunjukkan cakupan datanya.
Filter model, threshold, jenis transaksi, dan step ada di halaman 3 dan 4. Angkanya dihitung ulang di
PostgreSQL memakai kolom skor per model (`prob_lr`, `prob_rf`, `prob_gbt`).

## Tampilan

- Semua pengaturan ada di tombol **Tampilan & bahasa** di panel kiri, dan berlaku untuk semua halaman, grafik, dan tabel.
- **Bahasa Indonesia / Inggris**: teks, format angka (1.234,5 atau 1,234.5), dan kolom CSV ikut berubah.
  Bahasa awal diatur lewat `DEFAULT_LANG` di `prefs.py`.
- **Solid / Kaca**: gaya Kaca membuat kartu transparan dengan blur (`glass.css`, CSS standar). Kalau laptop terasa
  berat atau proyektor kurang jelas, pakai Solid. Tampilan awal diatur lewat `DEFAULT_STYLE` di `palettes.py`.
- Setiap pilihan langsung berlaku. Bahasa dan tampilan diingat browser selama satu tahun (cookie). Semua pilihan, termasuk
  filter, juga ditulis di alamat (URL), jadi tidak hilang saat di-refresh dan bisa dibagikan sebagai link.
- **Kustom**: pilih sendiri 6 warna. Warna yang terlalu samar terhadap latar digeser otomatis.
- Menambah palet: salin satu entri di `palettes.py`, ganti nama dan 6 warnanya untuk mode gelap dan terang.
  Urutannya: warna utama, empat warna kategori, lalu warna fraud.
- Mengganti tampilan awal: ubah `DEFAULT_MODE` dan `DEFAULT_PALETTE` di `palettes.py`.

## Menjalankan

Dengan Docker (dari folder `etl-batch`, container database sudah berjalan):

```bash
docker compose up -d --build streamlit
```

Buka http://localhost:8501. Kode di folder ini di-mount ke container, jadi tidak perlu build ulang.
Setelah mengubah file, jalankan `docker compose restart streamlit` supaya semua modul terbaca lagi.

Tanpa Docker (butuh Python 3.10+ dan database di `localhost:5433`):

```bash
pip install -r requirements.txt
PG_HOST=localhost PG_PORT=5433 PG_PASSWORD=isi_dari_env streamlit run app.py
```

Di PowerShell: `$env:PG_HOST="localhost"; $env:PG_PORT="5433"; $env:PG_PASSWORD="isi_dari_env"; streamlit run app.py`
