"""Halaman 2 · Pola Fraud (Rumusan Masalah 1): bagaimana fraud berbeda dari transaksi normal."""
import os

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import db
from theme import card, current, head, kpis, note, num, pct, ratio, rgba, short, show, style

VALID_START = int(os.getenv("VALID_START", 251))  # sama dengan docker-compose (bagian Airflow)


def _hourly(T, test_lo: int, test_hi: int):
    h = db.table("hourly_summary").sort_values("step")
    r = np.corrcoef(h.n_tx, h.n_fraud)[0, 1]
    with card("perjam"):
        head("Volume transaksi naik-turun mengikuti jam, jumlah fraud tidak",
             f"Korelasi keduanya hanya <b>r = {num(r, 2)}</b>. Fraud rata-rata <b>{num(h.n_fraud.mean(), 1)}</b> per jam, "
             f"ramai maupun sepi, jadi volume tidak membantu mendeteksi fraud.", "Seluruh data")
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.13, row_heights=[0.55, 0.45],
                            subplot_titles=("Transaksi per jam", "Fraud per jam"))
        fig.add_scatter(x=h.step, y=h.n_tx, mode="lines", line=dict(color=T.accent, width=1.4),
                        fill="tozeroy", fillcolor=rgba(T.accent, 0.15),
                        hovertemplate="Step %{x}<br>%{y:,.0f} transaksi<extra></extra>", row=1, col=1)
        fig.add_scatter(x=h.step, y=h.n_fraud, mode="lines", line=dict(color=T.fraud, width=1.3),
                        hovertemplate="Step %{x}<br>%{y:,.0f} fraud<extra></extra>", row=2, col=1)
        style(fig, 380, legend=False)
        for ann in fig.layout.annotations:
            ann.update(font=dict(size=12, color=T.ink2), x=0, xanchor="left")
        # Penanda periode: garis tegak di awal validasi, awal uji, dan akhir uji
        for x, lbl in ((1, "Latih"), (VALID_START, "Validasi"), (test_lo, "Uji"), (test_hi + 1, "Tidak dipakai model")):
            if x > 1:
                fig.add_vline(x=x - 0.5, line=dict(color=T.axis, width=1, dash="dot"))
            if x < h.step.max():
                fig.add_annotation(x=x, y=1, yref="y domain", text=lbl, showarrow=False, xanchor="left", yanchor="top",
                                   xshift=4, font=dict(size=11, color=T.ink2), bgcolor=rgba(T.card, 0.75))
        fig.update_xaxes(range=[0, h.step.max() + 1])
        fig.update_xaxes(title_text="Step (jam ke-)", row=2, col=1)
        fig.update_yaxes(tickformat=",.0f", row=1, col=1)
        fig.update_layout(margin=dict(t=26))
        show(fig, "perjam")


def _by_hour(T):
    bh = db.table("eda_by_hour").sort_values("hour_of_day")
    base = bh.n_fraud.sum() / bh.n_tx.sum()
    hi = bh.fraud_rate >= 3 * base
    busiest, top = bh.loc[bh.n_tx.idxmax()], bh.loc[bh.fraud_rate.idxmax()]
    with card("jam"):
        head("Porsi fraud tertinggi justru di jam sepi",
             f"Pukul {int(top.hour_of_day):02d}.00, <b>{pct(top.fraud_rate)}</b> transaksi adalah fraud. Di jam tersibuk "
             f"({int(busiest.hour_of_day):02d}.00) hanya {pct(busiest.fraud_rate, 2)}.", "Seluruh data")
        fig = go.Figure()
        for mask, name, col in ((hi, "≥ 3x rata-rata", T.fraud), (~hi, "Jam lain", T.normal)):
            d = bh[mask]
            fig.add_bar(x=d.hour_of_day, y=d.fraud_rate * 100, name=name, marker=dict(color=col, cornerradius=3),
                        customdata=np.stack([d.n_tx, d.n_fraud], axis=1),
                        hovertemplate="Pukul %{x:02d}.00<br>Fraud rate %{y:.2f}%<br>"
                                      "%{customdata[1]:,.0f} fraud dari %{customdata[0]:,.0f}<extra></extra>")
        fig.update_layout(barmode="overlay")
        fig.update_xaxes(title="Jam dalam hari", tickvals=list(range(0, 24, 3)),
                         ticktext=[f"{x:02d}" for x in range(0, 24, 3)])
        fig.update_yaxes(ticksuffix="%", nticks=6)
        show(style(fig, 270), "jam")
        note("Sebagian adalah artefak simulasi: transaksi normal hampir tidak ada di jam itu. "
             "Fitur jam bisa dimatikan (USE_HOUR_FEATURE=0) untuk pembanding.")


def _amount(T, stats):
    b = db.table("eda_amount_bins").copy()
    b["share"] = b.n_tx / b.groupby("is_fraud").n_tx.transform("sum")
    above = {k: b[(b.is_fraud == k) & (b.bin >= 6)].share.sum() for k in (0, 1)}
    with card("nominal"):
        head("Nominal fraud jauh lebih besar",
             f"<b>{pct(above[1], 0)}</b> fraud bernilai 1 juta ke atas, dibanding {pct(above[0], 0)} transaksi normal.",
             "Seluruh data")
        fig = go.Figure()
        for k, name, col in ((0, "Normal", T.normal2), (1, "Fraud", T.fraud)):
            d = b[b.is_fraud == k].sort_values("bin")
            fig.add_scatter(x=d.bin, y=d.share * 100, mode="lines", line=dict(color=col, width=2, shape="hvh"), name=name,
                            fill="tozeroy", fillcolor=rgba(col, 0.16),
                            hovertemplate=name + ": %{y:.1f}%<extra></extra>")
        fig.update_xaxes(title="Nominal per transaksi (skala log)", tickvals=list(range(9)), hoverformat=".2f",
                         ticktext=["1", "10", "100", "1 rb", "10 rb", "100 rb", "1 jt", "10 jt", "100 jt"])
        fig.update_yaxes(ticksuffix="%", nticks=6)
        show(style(fig, 270), "nominal")
        cap = " Nominal fraud berhenti di 10 juta, kemungkinan batas dari simulator." \
            if stats.loc[1, "max_amount"] <= 10_000_000 else ""
        note("Tiap garis dihitung terhadap kelasnya sendiri, jadi yang dibandingkan adalah bentuk sebarannya." + cap)


def _dest_new(T):
    piv = db.table("eda_dest_new").pivot_table(index="dest_is_new", columns="is_fraud", values="n_tx",
                                               aggfunc="sum").fillna(0)
    rate = piv[1] / (piv[0] + piv[1])
    with card("tujuan"):
        head(f"Akun tujuan baru {ratio(rate.get(1, 0), rate.get(0, 0))} lebih berisiko",
             "Akun baru = belum pernah menerima dana sebelumnya. TRANSFER & CASH_OUT, step 1–400.", "Data model")
        y = [rate.get(0, 0) * 100, rate.get(1, 0) * 100]
        fig = go.Figure(go.Bar(
            y=["Sudah punya riwayat", "Akun tujuan baru"], x=y, orientation="h", width=0.5,
            marker=dict(color=[T.normal, T.fraud], cornerradius=4), text=[pct(v / 100, 2) for v in y],
            textposition="outside", textfont=dict(color=T.ink, size=13), cliponaxis=False,
            customdata=[[piv.loc[i].sum(), piv.loc[i].get(1, 0)] for i in (0, 1)],
            hovertemplate="%{y}<br>%{customdata[1]:,.0f} fraud dari %{customdata[0]:,.0f}<extra></extra>"))
        fig.update_xaxes(range=[0, max(y) * 1.2], showticklabels=False, showline=False)
        fig.update_yaxes(showgrid=False)
        show(style(fig, 170, legend=False), "tujuan")
        note("Dihitung dengan window function PySpark yang hanya melihat ke belakang, jadi tanpa kebocoran data.")


def _rule(T):
    flg = db.table("eda_flagged")
    tot = flg[flg.is_fraud == 1].n_tx.sum()
    tp = flg[(flg.is_fraud == 1) & (flg.is_flagged_fraud == 1)].n_tx.sum()
    fp = flg[(flg.is_fraud == 0) & (flg.is_flagged_fraud == 1)].n_tx.sum()
    with card("aturan"):
        head("Aturan lama hampir tidak menangkap apa pun",
             f"<code>isFlaggedFraud</code> menandai <b>{num(tp)}</b> dari {num(tot)} fraud "
             f"({pct(tp / tot if tot else 0, 2)}), dengan {num(fp)} salah tandai.", "Seluruh data")
        fig = go.Figure()
        for name, v, col in (("Ditandai aturan", tp, T.accent), ("Lolos", tot - tp, T.fraud)):
            fig.add_bar(y=["Fraud"], x=[v], name=f"{name}: {num(v)}", orientation="h", width=0.42, marker_color=col,
                        hovertemplate=f"{name}: %{{x:,.0f}}<extra></extra>")
        fig.update_layout(barmode="stack")
        fig.update_xaxes(tickformat=",.0f", nticks=5)
        fig.update_yaxes(showticklabels=False, showgrid=False)
        show(style(fig, 170), "aturan")
        note("Bandingkan dengan halaman Performa Model: model menangkap jauh lebih banyak, dengan konsekuensi alert palsu.")


def render():
    T = current()
    lo, hi, _ = db.test_range()
    stats = db.table("eda_amount_stats").set_index("is_fraud")
    med, mean = stats.median_amount, stats.mean_amount
    kpis([
        ("payments", "Median nominal fraud", short(med[1]), f"{ratio(med[1], med[0])} median normal ({short(med[0])})", "fraud"),
        ("functions", "Rata-rata nominal fraud", short(mean[1]), f"{ratio(mean[1], mean[0])} rata-rata normal ({short(mean[0])})"),
        ("bar_chart", "Persentil 90 fraud", short(stats.p90_amount[1]), f"transaksi normal {short(stats.p90_amount[0])}"),
        ("vertical_align_top", "Nominal fraud terbesar", short(stats.max_amount[1]), f"transaksi normal {short(stats.max_amount[0])}"),
    ])
    _hourly(T, lo, hi)
    a, b = st.columns(2)
    with a:
        _by_hour(T)
    with b:
        _amount(T, stats)
    a, b = st.columns(2)
    with a:
        _dest_new(T)
    with b:
        _rule(T)
