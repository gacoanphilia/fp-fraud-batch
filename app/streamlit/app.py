"""Dashboard Deteksi Fraud Mobile Money (PaySim).

Membaca tabel hasil pipeline batch (Airflow + PySpark + Spark MLlib) dari PostgreSQL fraud_warehouse.
Jalankan:  streamlit run app.py
"""

import streamlit as st

import browser
import db
import prefs
from i18n import L, tr
from palettes import CUSTOM, CUSTOM_LABELS, MODES, PALETTES, STYLES
from prefs import LANGS
from theme import MODEL_SHORT, PROB_COL, card, html, icon, inject_css, num
from views import alert, model, pola, ringkasan, tentang

st.set_page_config(
    page_title="Deteksi Fraud · PaySim", page_icon=":material/shield:", layout="wide", initial_sidebar_state="auto"
)

# --- Ingat pilihan pengguna --------------------------------------------------
# Halaman disimpan di alamat (URL); bahasa dan tampilan diurus prefs.py.
PAGE_IDS = ["ringkasan", "pola", "model", "alert", "tentang"]
ss, qp = st.session_state, st.query_params
if "hal" not in ss:
    ss.hal = qp.get("hal") if qp.get("hal") in PAGE_IDS else PAGE_IDS[0]
    prefs.load()
prefs.keep()

inject_css()

# id halaman: (ikon, judul, penjelasan)
PAGES = {
    "ringkasan": (
        "dashboard",
        L("Ringkasan Transaksi", "Transaction Overview"),
        L("Gambaran seluruh data dan hasil model dalam satu layar", "All data and model results on one screen"),
    ),
    "pola": (
        "monitoring",
        L("Pola Fraud", "Fraud Patterns"),
        L("Apa yang membedakan fraud dari transaksi normal", "What sets fraud apart from normal transactions"),
    ),
    "model": (
        "model_training",
        L("Performa Model", "Model Performance"),
        L(
            "Seberapa baik model mendeteksi fraud, dan akibat memilih threshold",
            "How well the models detect fraud, and what the threshold changes",
        ),
    ),
    "alert": (
        "policy_alert",
        L("Transaksi Terindikasi", "Flagged Transactions"),
        L("Daftar periksa analis, mulai dari skor tertinggi", "The analyst's review list, highest score first"),
    ),
    "tentang": (
        "info",
        L("Proyek & Tim", "Project & Team"),
        L("Tujuan, temuan, dan cara kerja proyek ini", "Goals, findings, and how this project works"),
    ),
}
GROUPS = {"dasbor": (L("Dasbor", "Dashboard"), PAGE_IDS[:4]), "tentang": (L("Tentang Kami", "About Us"), PAGE_IDS[4:])}


# --- Panel kiri: tombol tampilan, lalu menu per kelompok ---------------------
def go(page_id):
    ss.hal = page_id
    ss.klik_menu = ss.get("klik_menu", 0) + 1
    ss.tutup_menu = True


def display_settings():
    with (
        st.container(key="setelan"),
        st.popover(L("Tampilan & bahasa", "Display & language"), icon=":material/tune:", width="stretch"),
    ):
        html(f'<p class="sec">{L("Bahasa", "Language")}</p>')
        st.radio("Bahasa", list(LANGS), key="bahasa", horizontal=True, label_visibility="collapsed", format_func=LANGS.get)
        html(f'<p class="sec">{L("Mode dan gaya", "Mode and style")}</p>')
        st.radio(
            "Mode",
            list(MODES),
            key="mode",
            horizontal=True,
            label_visibility="collapsed",
            format_func=lambda m: {
                "gelap": f":material/dark_mode: {L('Gelap', 'Dark')}",
                "terang": f":material/light_mode: {L('Terang', 'Light')}",
            }[m],
        )
        st.radio(
            "Gaya",
            STYLES,
            key="gaya",
            horizontal=True,
            label_visibility="collapsed",
            format_func=lambda g: {"Solid": ":material/square: Solid", "Kaca": f":material/blur_on: {L('Kaca', 'Glass')}"}[
                g
            ],
        )
        html(f'<p class="sec">{L("Palet warna", "Color palette")}</p>')
        st.radio("Palet warna", [*PALETTES, CUSTOM], key="palet", label_visibility="collapsed", format_func=tr)
        if ss.palet == CUSTOM:
            cols = st.columns(3) + st.columns(3)
            for i, (lab_id, lab_en) in enumerate(CUSTOM_LABELS):
                cols[i].color_picker(L(lab_id, lab_en), key=f"kustom_{i}")
            html(
                f'<p class="note">{L("Warna yang terlalu samar otomatis digeser sedikit supaya tetap terbaca.", "Colors that are too faint are adjusted slightly to stay readable.")}</p>'
            )




with st.sidebar:
    html(
        f'<div class="brand"><div class="logo">{icon("shield")}</div>'
        f"<div><b>{L('Deteksi Fraud', 'Fraud Detection')}</b><small>Mobile money · PaySim</small></div></div>"
    )
    display_settings()
    for gid, (title, ids) in GROUPS.items():
        with st.container(key=f"grup_{gid}"), st.expander(title, expanded=True):
            for pid in ids:
                st.button(
                    PAGES[pid][1],
                    key=f"nav_{pid}",
                    icon=f":material/{PAGES[pid][0]}:",
                    width="stretch",
                    type="primary" if ss.hal == pid else "secondary",
                    on_click=go,
                    args=(pid,),
                )
    with st.container(key="muat"):
        if st.button(L("Muat ulang data", "Reload data"), icon=":material/refresh:", width="stretch"):
            st.cache_data.clear()
            st.rerun()

# --- Kepala halaman dan pemeriksaan data -------------------------------------
page = ss.hal
ready, msg = db.pipeline_status()
info = ""
if ready:
    mm = db.table("model_metrics")
    models = [m for m in PROB_COL if m in set(mm.model)]
    best = mm.loc[mm.is_best == True, "model"]  # noqa: E712
    best = best.iloc[0] if not best.empty else models[0]
    lo, hi, types_all = db.test_range()
    thresholds = {m: float(mm.loc[mm.model == m, "threshold"].iloc[0]) for m in models}
    limits = (MODEL_SHORT, thresholds, best, types_all, lo, hi)
    prefs.load_filters(*limits)
    # Tulis semua pilihan ke alamat (URL), jadi tidak hilang saat halaman di-refresh
    state = {**prefs.as_params(), "hal": ss.hal, **prefs.filter_params(*limits)}
    if qp.to_dict() != state:
        qp.from_dict(state)
    info = (
        f"<span>{L('Data uji', 'Test data')} <b>step {lo}–{hi}</b></span>"
        f"<span>{L('Model terbaik', 'Best model')} <b class='long'>{best}</b><b class='brief'>{MODEL_SHORT[best]}</b></span>"
    )
html(
    f'<div class="top"><div><div class="h">{PAGES[page][1]}</div><div class="s">{PAGES[page][2]}</div></div>'
    f'<div class="info">{info}</div></div>'
)

with st.container(key="skrip"):  # elemen tanpa tempat di tata letak
    browser.to_top_button(L("Kembali ke atas", "Back to top"))
    prefs.write_cookie()
    if ss.pop("tutup_menu", False):
        browser.close_menu_on_phone(ss.klik_menu)

if page == "tentang":  # tetap bisa dibuka walau database belum siap
    tentang.render(mm if ready else None, best if ready else None)
    st.stop()
if not ready:
    st.warning(msg)
    st.markdown(
        L(
            "Langkah: buka Airflow di http://localhost:8081, aktifkan DAG `paysim_fraud_batch_pipeline`, "
            "tunggu keenam task selesai, lalu muat ulang halaman ini.",
            "Steps: open Airflow at http://localhost:8081, enable the `paysim_fraud_batch_pipeline` DAG, "
            "wait for all six tasks to finish, then reload this page.",
        )
    )
    st.stop()


def filters():
    """Baris filter untuk halaman yang memakai data uji."""
    with card("filter"):
        a, b, c, d = st.columns([1.15, 1.25, 1.35, 1.25], gap="medium")
        m = a.selectbox(
            "Model", models, key="f_model", format_func=lambda x: x + (L(" (terbaik)", " (best)") if x == best else "")
        )
        default = thresholds[m]  # tiap model punya slider sendiri, jadi threshold-nya diingat per model
        thr = b.slider(
            L("Threshold skor", "Score threshold"),
            0.001,
            0.999,
            step=0.001,
            format="%.3f",
            key=f"f_thr_{m}",
            help=L(
                f"Transaksi dengan skor ≥ threshold dianggap fraud. Bawaan {MODEL_SHORT[m]}: "
                f"{num(default, 3)}, dipilih dari data validasi.",
                f"Transactions scoring ≥ the threshold are treated as fraud. {MODEL_SHORT[m]} default: "
                f"{num(default, 3)}, chosen on validation data.",
            ),
        )
        types = c.multiselect(L("Jenis transaksi", "Transaction type"), types_all, key="f_types")
        d1, d2 = (lo - 1) // 24 + 1, (hi - 1) // 24 + 1
        steps = d.slider(
            L("Rentang step (jam ke-)", "Step range (hour)"),
            lo,
            hi,
            key="f_steps",
            help=L(
                f"Step {lo}–{hi} = hari ke-{d1} sampai ke-{d2} simulasi", f"Steps {lo}–{hi} = simulation days {d1} to {d2}"
            ),
        )
    if not types:
        st.warning(L("Pilih minimal satu jenis transaksi.", "Select at least one transaction type."))
        st.stop()
    if thr == prefs.slider_default(default):
        thr = default  # pakai nilai asli tanpa pembulatan, supaya angkanya sama persis dengan Ringkasan
    return m, thr, types, steps


if page == "ringkasan":
    ringkasan.render(mm, best)
elif page == "pola":
    pola.render()
elif page == "model":
    model.render(*filters())
else:
    alert.render(*filters())
