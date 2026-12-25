"""Dashboard Deteksi Fraud Mobile Money (PaySim).

Membaca tabel hasil pipeline batch (Airflow + PySpark + Spark MLlib) dari PostgreSQL fraud_warehouse.
Jalankan:  streamlit run app.py
"""
import re

import streamlit as st

import db
from palettes import CUSTOM, CUSTOM_DEFAULT, CUSTOM_LABELS, DEFAULT_MODE, DEFAULT_PALETTE, DEFAULT_STYLE, MODES, PALETTES, STYLES
from theme import MODEL_SHORT, PROB_COL, card, html, icon, inject_css, num
from views import alert, model, pola, ringkasan

st.set_page_config(page_title="Deteksi Fraud · PaySim", page_icon=":material/shield:", layout="wide",
                   initial_sidebar_state="expanded")

PAGES = {
    "Ringkasan Transaksi": ("dashboard", "Gambaran seluruh data dan hasil model dalam satu layar"),
    "Pola Fraud": ("monitoring", "Apa yang membedakan fraud dari transaksi normal"),
    "Performa Model": ("model_training", "Seberapa baik model mendeteksi fraud, dan akibat memilih threshold"),
    "Transaksi Terindikasi": ("policy_alert", "Daftar periksa analis, mulai dari skor tertinggi"),
}

# --- Ingat pilihan pengguna --------------------------------------------------
# Mode, gaya, palet, dan halaman disimpan di alamat (URL), jadi tidak hilang saat halaman dimuat ulang.
ss, qp = st.session_state, st.query_params
if "mode" not in ss:
    ss.mode = qp.get("mode") if qp.get("mode") in MODES else DEFAULT_MODE
    ss.gaya = qp.get("gaya") if qp.get("gaya") in STYLES else DEFAULT_STYLE
    ss.palet = qp.get("palet") if qp.get("palet") in [*PALETTES, CUSTOM] else DEFAULT_PALETTE
    ss.hal = qp.get("hal") if qp.get("hal") in PAGES else next(iter(PAGES))
    saved = qp.get("warna", "").split("-")
    ok = len(saved) == 6 and all(re.fullmatch(r"[0-9a-fA-F]{6}", c) for c in saved)
    for i, c in enumerate(CUSTOM_DEFAULT):
        ss[f"kustom_{i}"] = "#" + saved[i] if ok else c
# Streamlit menghapus nilai widget yang sedang tidak tampil; baris ini membuat filter
# (awalan f_) dan warna kustom tetap tersimpan saat pindah halaman.
for k in list(ss.keys()):
    if str(k).startswith(("f_", "kustom_")):
        ss[k] = ss[k]

inject_css()

# --- Panel kiri: menu dan tampilan -------------------------------------------
with st.sidebar:
    html(f'<div class="brand"><div class="logo">{icon("shield")}</div>'
         f'<div><b>Deteksi Fraud</b><small>Mobile money · PaySim</small></div></div>')
    page = st.radio("Halaman", list(PAGES), key="hal", label_visibility="collapsed",
                    format_func=lambda p: f":material/{PAGES[p][0]}: {p}")
    html('<p class="sec">Tampilan</p>')
    st.radio("Mode", list(MODES), key="mode", horizontal=True, label_visibility="collapsed",
             format_func=lambda m: {"gelap": ":material/dark_mode: Gelap", "terang": ":material/light_mode: Terang"}[m])
    st.radio("Gaya", STYLES, key="gaya", horizontal=True, label_visibility="collapsed",
             format_func=lambda g: {"Solid": ":material/square: Solid", "Kaca": ":material/blur_on: Kaca"}[g])
    html('<p class="sec">Palet warna</p>')
    st.radio("Palet warna", [*PALETTES, CUSTOM], key="palet", label_visibility="collapsed")
    if ss.palet == CUSTOM:
        cols = st.columns(3) + st.columns(3)
        for i, lab in enumerate(CUSTOM_LABELS):
            cols[i].color_picker(lab, key=f"kustom_{i}")
        html('<p class="note">Warna yang terlalu samar otomatis digeser sedikit supaya tetap terbaca.</p>')
    if st.button("Muat ulang data", icon=":material/refresh:", width="stretch"):
        st.cache_data.clear()
        st.rerun()

state = {"mode": ss.mode, "gaya": ss.gaya, "palet": ss.palet, "hal": ss.hal}
if ss.palet == CUSTOM:
    state["warna"] = "-".join(ss[f"kustom_{i}"].lstrip("#") for i in range(6))
if qp.to_dict() != state:
    qp.from_dict(state)

# --- Data siap? --------------------------------------------------------------
ok, msg = db.pipeline_status()
if not ok:
    st.warning(msg)
    st.markdown("Langkah: buka Airflow di http://localhost:8081, trigger DAG `paysim_fraud_batch_pipeline`, "
                "tunggu keenam task selesai, lalu muat ulang halaman ini.")
    st.stop()

mm = db.table("model_metrics")
models = [m for m in PROB_COL if m in set(mm.model)]
best = mm.loc[mm.is_best == True, "model"]  # noqa: E712
best = best.iloc[0] if not best.empty else models[0]
lo, hi, types_all = db.test_range()

html(f'<div class="top"><div><div class="h">{page}</div><div class="s">{PAGES[page][1]}</div></div>'
     f'<div class="info"><span>Data uji <b>step {lo}–{hi}</b></span>'
     f'<span>Model terbaik <b>{best}</b></span></div></div>')


def filters():
    """Baris filter untuk halaman yang memakai data uji."""
    with card("filter"):
        a, b, c, d = st.columns([1.15, 1.25, 1.35, 1.25], gap="medium")
        ss.setdefault("f_model", best)
        m = a.selectbox("Model", models, key="f_model",
                        format_func=lambda x: f"{x}{' (terbaik)' if x == best else ''}")
        default = float(mm.loc[mm.model == m, "threshold"].iloc[0])
        # Kunci slider ikut nama model: saat model diganti, threshold kembali ke bawaan model itu
        ss.setdefault(f"f_thr_{m}", min(max(round(default, 3), 0.001), 0.999))
        thr = b.slider("Threshold skor", 0.001, 0.999, step=0.001, format="%.3f", key=f"f_thr_{m}",
                       help=f"Transaksi dengan skor ≥ threshold dianggap fraud. Bawaan {MODEL_SHORT[m]}: "
                            f"{num(default, 3)}, dipilih dari data validasi.")
        ss.setdefault("f_types", types_all)
        types = c.multiselect("Jenis transaksi", types_all, key="f_types")
        ss.setdefault("f_steps", (lo, hi))
        steps = d.slider("Rentang step (jam ke-)", lo, hi, key="f_steps",
                         help=f"Step {lo}–{hi} = hari ke-{(lo - 1) // 24 + 1} sampai ke-{(hi - 1) // 24 + 1} simulasi")
    if not types:
        st.warning("Pilih minimal satu jenis transaksi.")
        st.stop()
    return m, thr, types, steps


if page == "Ringkasan Transaksi":
    ringkasan.render(mm, best)
elif page == "Pola Fraud":
    pola.render()
elif page == "Performa Model":
    model.render(*filters())
else:
    alert.render(*filters())
