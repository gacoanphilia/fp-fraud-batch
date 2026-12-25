"""Dashboard Deteksi Fraud Mobile Money (PaySim).

Membaca tabel hasil pipeline batch (Airflow + PySpark + Spark MLlib) dari PostgreSQL fraud_warehouse.
Jalankan:  streamlit run app.py
"""

import re

import streamlit as st

import db
from i18n import DEFAULT_LANG, L, LANGS, tr
from palettes import (
    CUSTOM,
    CUSTOM_DEFAULT,
    CUSTOM_LABELS,
    DEFAULT_MODE,
    DEFAULT_PALETTE,
    DEFAULT_STYLE,
    MODES,
    PALETTES,
    STYLES,
)
from theme import MODEL_SHORT, PROB_COL, card, html, icon, inject_css, num
from views import alert, model, pola, ringkasan, tentang

st.set_page_config(
    page_title="Deteksi Fraud · PaySim", page_icon=":material/shield:", layout="wide", initial_sidebar_state="expanded"
)

# --- Ingat pilihan pengguna --------------------------------------------------
# Bahasa, tampilan, dan halaman disimpan di alamat (URL), jadi tidak hilang saat halaman dimuat ulang.
PAGE_IDS = ["ringkasan", "pola", "model", "alert", "tentang"]
ss, qp = st.session_state, st.query_params


def restore(key, options, default):
    ss[key] = qp.get(key) if qp.get(key) in options else default


if "mode" not in ss:
    restore("bahasa", LANGS, DEFAULT_LANG)
    restore("mode", MODES, DEFAULT_MODE)
    restore("gaya", STYLES, DEFAULT_STYLE)
    restore("palet", [*PALETTES, CUSTOM], DEFAULT_PALETTE)
    restore("hal", PAGE_IDS, PAGE_IDS[0])
    saved = qp.get("warna", "").split("-")
    valid = len(saved) == 6 and all(re.fullmatch(r"[0-9a-fA-F]{6}", c) for c in saved)
    for i, c in enumerate(CUSTOM_DEFAULT):
        ss[f"kustom_{i}"] = "#" + saved[i] if valid else c
# Streamlit menghapus nilai widget yang sedang tidak tampil; baris ini membuat filter
# (awalan f_) dan warna kustom tetap tersimpan saat pindah halaman.
for k in list(ss.keys()):
    if str(k).startswith(("f_", "kustom_")):
        ss[k] = ss[k]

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

state = {k: ss[k] for k in ("bahasa", "mode", "gaya", "palet", "hal")}
if ss.palet == CUSTOM:
    state["warna"] = "-".join(ss[f"kustom_{i}"].lstrip("#") for i in range(6))
if qp.to_dict() != state:
    qp.from_dict(state)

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
    info = (
        f"<span>{L('Data uji', 'Test data')} <b>step {lo}–{hi}</b></span>"
        f"<span>{L('Model terbaik', 'Best model')} <b>{best}</b></span>"
    )
html(
    f'<div class="top"><div><div class="h">{PAGES[page][1]}</div><div class="s">{PAGES[page][2]}</div></div>'
    f'<div class="info">{info}</div></div>'
)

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
        ss.setdefault("f_model", best)
        m = a.selectbox(
            "Model", models, key="f_model", format_func=lambda x: x + (L(" (terbaik)", " (best)") if x == best else "")
        )
        default = float(mm.loc[mm.model == m, "threshold"].iloc[0])
        # Kunci slider ikut nama model: saat model diganti, threshold kembali ke bawaan model itu
        ss.setdefault(f"f_thr_{m}", min(max(round(default, 3), 0.001), 0.999))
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
        ss.setdefault("f_types", types_all)
        types = c.multiselect(L("Jenis transaksi", "Transaction type"), types_all, key="f_types")
        ss.setdefault("f_steps", (lo, hi))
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
    return m, thr, types, steps


if page == "ringkasan":
    ringkasan.render(mm, best)
elif page == "pola":
    pola.render()
elif page == "model":
    model.render(*filters())
else:
    alert.render(*filters())
