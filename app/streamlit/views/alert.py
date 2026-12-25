"""Halaman 4 · Transaksi Terindikasi (Rumusan Masalah 3): daftar kerja analis."""
import plotly.graph_objects as go
import streamlit as st

import db
from theme import (MODEL_SHORT, card, current, esc, head, kpis, meter, note, num, pct, pill, short, show, style, table)

SHOW_LIMIT = 200         # baris yang ditampilkan di tabel
EXPORT_LIMIT = 100_000   # baris maksimum untuk unduhan CSV
SORTS = {"Skor tertinggi": ("skor", False), "Nominal terbesar": ("nominal", False), "Waktu terbaru": ("step", False)}


def _workload(T, by):
    top = by.loc[by.alert.idxmax()]
    with card("beban"):
        head(f"Rata-rata {num(by.alert.mean(), 1)} alert risiko tinggi per jam",
             f"Paling banyak <b>{num(top.alert)}</b> di step {int(top.step)} (hari ke-{int((top.step - 1) // 24 + 1)}, "
             f"pukul {int((top.step - 1) % 24):02d}.00). Berguna untuk memperkirakan jumlah analis.", "Data uji")
        fig = go.Figure()
        for y, name, col in ((by.alert_benar, "Alert benar (fraud)", T.fraud),
                             (by.alert - by.alert_benar, "Alert palsu", T.normal)):
            fig.add_bar(x=by.step, y=y, name=name, marker_color=col,
                        hovertemplate="Step %{x}<br>" + name + ": %{y:,.0f}<extra></extra>")
        fig.update_layout(barmode="stack", bargap=0.18)
        fig.update_xaxes(title="Step (jam ke-)")
        fig.update_yaxes(nticks=5)
        show(style(fig, 290), "beban")


def _accounts(df):
    top = (df.groupby("akun_tujuan").agg(alert=("skor", "size"), nominal=("nominal", "sum"))
           .sort_values(["alert", "nominal"], ascending=False).head(7).reset_index())
    single = top.alert.max() <= 1
    with card("akun"):
        head("Akun tujuan dengan alert terbanyak",
             "Tiap alert menuju akun berbeda, jadi diurutkan menurut nominal." if single
             else "Akun yang berulang layak didahulukan: bisa jadi akun penampung.", "Data uji")
        table([[esc(r.akun_tujuan), num(r.alert), short(r.nominal)] for r in top.itertuples()],
              ["Akun tujuan", "Alert", "Nominal"], "lrr")


def _list(df, model, thr):
    with card("daftar"):
        a, b, c = st.columns([2.2, 1, 1], vertical_alignment="bottom")
        cari = b.text_input("Cari akun", key="f_cari", placeholder="mis. C123").strip().upper()
        urut = c.selectbox("Urutkan", list(SORTS), key="f_urut")
        if cari:
            df = df[df.akun_asal.str.contains(cari, regex=False) | df.akun_tujuan.str.contains(cari, regex=False)]
        col, asc = SORTS[urut]
        df = df.sort_values(col, ascending=asc, kind="stable")
        view = df.head(SHOW_LIMIT)
        with a:
            head("Daftar periksa", f"Menampilkan <b>{num(len(view))}</b> dari {num(len(df))} transaksi. "
                                   "Selengkapnya ada di CSV.")
        if df.empty:
            note("Tidak ada akun yang cocok dengan pencarian ini.")
            return
        table([[f"Hari {r.hari}, {r.jam:02d}.00", pill(esc(r.jenis)), num(r.nominal), esc(r.akun_asal), esc(r.akun_tujuan),
                "Baru" if r.dest_is_new else f"{num(r.riwayat_tujuan)}x menerima", meter(r.skor, num(r.skor, 3)),
                pill(r.risiko, "fraud" if r.risiko == "Tinggi" else ""),
                pill("Fraud", "fraud") if r.label_fraud == "Fraud" else pill("Normal")] for r in view.itertuples()],
              ["Waktu", "Jenis", "Nominal", "Akun asal", "Akun tujuan", "Riwayat tujuan", "Skor", "Risiko", "Label asli"],
              "llrllllll", height=460)
        a, b = st.columns([1, 2.6], vertical_alignment="center")
        a.download_button(f"Unduh CSV ({num(len(df))} baris)", df.to_csv(index=False).encode("utf-8"), width="stretch",
                          icon=":material/download:", mime="text/csv",
                          file_name=f"transaksi_terindikasi_{MODEL_SHORT[model]}_t{thr:.3f}.csv")
        with b:
            note("Label asli hanya untuk evaluasi. Di sistem nyata, label baru diketahui setelah investigasi."
                 + (f" Unduhan dibatasi {num(EXPORT_LIMIT)} baris berskor tertinggi." if len(df) >= EXPORT_LIMIT else ""))


def render(model, thr, types, steps):
    T = current()
    with card("saring"):
        a, b, c = st.columns([1.1, 1.1, 1.4], vertical_alignment="bottom", gap="medium")
        min_amount = float(a.number_input("Nominal minimum", min_value=0, step=100_000, format="%d", key="f_min"))
        medium = b.toggle("Sertakan risiko sedang", key="f_sedang",
                          help=f"Tinggi: skor ≥ {num(thr, 3)}. Sedang: skor ≥ {num(thr / 2, 3)} (setengah threshold).")
        only_new = c.toggle("Hanya akun tujuan baru", key="f_baru")
    args = (model, thr, tuple(types), tuple(steps))
    s = db.alert_summary(*args, medium, min_amount, only_new)
    if s["n"] == 0:
        st.info("Tidak ada transaksi yang memenuhi filter ini. Coba turunkan threshold atau nominal minimum.")
        return
    kpis([
        ("policy_alert", "Transaksi terindikasi", num(s["n"]), f"{num(s['n_high'])} di antaranya risiko tinggi"),
        ("gpp_bad", "Terbukti fraud", num(s["n_fraud"]), f"{pct(s['n_fraud'] / s['n'])} dari daftar", "fraud"),
        ("payments", "Total nominal", short(s["amount"]), f"rata-rata {short(s['amount'] / s['n'])} per transaksi"),
        ("person_add", "Ke akun tujuan baru", pct(s["share_new_dest"], 0), f"{num(s['n_dest'])} akun tujuan berbeda"),
    ])
    df = db.alerts(*args, medium, min_amount, only_new, EXPORT_LIMIT)
    df = df.rename(columns={"type": "jenis", "amount": "nominal", "name_orig": "akun_asal", "name_dest": "akun_tujuan",
                            "dest_prior_count": "riwayat_tujuan", "is_fraud": "label_fraud",
                            "is_flagged_fraud": "ditandai_aturan"})
    df["label_fraud"] = df.label_fraud.map({1: "Fraud", 0: "Normal"})
    df["ditandai_aturan"] = df.ditandai_aturan.map({1: "Ya", 0: "Tidak"})
    df["nominal"] = df.nominal.round(0)

    a, b = st.columns([2.3, 1])
    with a:
        _workload(T, db.alerts_by_step(*args, min_amount, only_new))
    with b:
        _accounts(df)
    _list(df, model, thr)
