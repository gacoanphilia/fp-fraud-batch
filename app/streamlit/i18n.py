"""Dua bahasa: Indonesia dan Inggris.

- Teks di kode ditulis berdampingan: L("teks Indonesia", "English text").
- Teks yang datang dari database (hasil pipeline) diterjemahkan lewat kamus DATA dengan fungsi tr().
"""
import streamlit as st

LANGS = {"id": "Indonesia", "en": "English"}
DEFAULT_LANG = "id"

DATA = {
    # Tabel data_quality
    "Jumlah baris": "Row count",
    "Nilai kosong (null)": "Missing values (null)",
    "Baris duplikat": "Duplicate rows",
    "Rentang step": "Step range",
    "Nominal negatif": "Negative amounts",
    "Nominal = 0": "Zero amounts",
    "Jenis transaksi tidak dikenal": "Unknown transaction types",
    "Label isFraud di luar 0/1": "isFraud labels other than 0/1",
    "Akun merchant (M) di luar PAYMENT": "Merchant accounts (M) outside PAYMENT",
    "Transaksi fraud": "Fraud transactions",
    "Ditandai isFlaggedFraud": "Flagged by isFlaggedFraud",
    "cek": "check",
    "dicatat": "noted",
    # Tabel feature_importance dan model_metrics
    "Nominal (log)": "Amount (log)",
    "Jenis = TRANSFER": "Type = TRANSFER",
    "Riwayat akun tujuan (log)": "Recipient history (log)",
    "Akun tujuan baru": "New recipient",
    "Jam dalam hari (sin)": "Hour of day (sin)",
    "Jam dalam hari (cos)": "Hour of day (cos)",
    "Selisih saldo pengirim": "Sender balance gap",
    "Selisih saldo penerima": "Recipient balance gap",
    "Aturan isFlaggedFraud": "isFlaggedFraud rule",
    # Tingkat risiko
    "Tinggi": "High",
    "Sedang": "Medium",
    "Rendah": "Low",
    # Nama palet (palettes.py)
    "Hijau Neon": "Neon Green",
    "Pelangi": "Rainbow",
    "Permen": "Candy",
    "Senja": "Sunset",
    "Laut": "Ocean",
    "Ramah Buta Warna": "Colorblind Safe",
    "Kustom": "Custom",
}


def lang() -> str:
    return st.session_state.get("bahasa", DEFAULT_LANG)


def L(indonesia: str, english: str) -> str:
    return english if lang() == "en" else indonesia


def tr(text) -> str:
    """Terjemahkan teks dari database. Yang tidak ada di kamus dibiarkan apa adanya."""
    return DATA.get(str(text), str(text)) if lang() == "en" else str(text)
