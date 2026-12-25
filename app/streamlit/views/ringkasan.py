"""Halaman 1 · Ringkasan Transaksi: seluruh cerita dalam satu layar."""

import numpy as np
import plotly.graph_objects as go
import streamlit as st

import db
from i18n import L, tr
from theme import (
    MODEL_SHORT,
    card,
    current,
    esc,
    head,
    html,
    kpis,
    meter,
    num,
    pct,
    pill,
    ratio,
    relocale,
    rgba,
    short,
    show,
    style,
    table,
)


def _all():
    return L("Seluruh data", "All data")


def _test():
    return L("Data uji", "Test data")


def _daily(h, T):
    d = h.groupby("day").agg(n_tx=("n_tx", "sum"), n_fraud=("n_fraud", "sum")).reset_index()
    a, b = st.columns([1.35, 1])
    with a, card("volume"):
        head(
            L(
                f"Volume hari teramai {ratio(d.n_tx.max(), d.n_tx.min())} hari tersepi",
                f"The busiest day has {ratio(d.n_tx.max(), d.n_tx.min())} the volume of the quietest",
            ),
            L(
                f"Paling ramai {short(d.n_tx.max())} transaksi (hari ke-{int(d.day[d.n_tx.idxmax()])}), paling sepi "
                f"{short(d.n_tx.min())} (hari ke-{int(d.day[d.n_tx.idxmin()])}).",
                f"Busiest {short(d.n_tx.max())} transactions (day {int(d.day[d.n_tx.idxmax()])}), quietest "
                f"{short(d.n_tx.min())} (day {int(d.day[d.n_tx.idxmin()])}).",
            ),
            _all(),
        )
        fig = go.Figure(
            go.Scatter(
                x=d.day,
                y=d.n_tx,
                mode="lines",
                line=dict(color=T.accent, width=2.2),
                fill="tozeroy",
                fillcolor=rgba(T.accent, 0.18),
                hovertemplate=L(
                    "Hari ke-%{x}<br>%{y:,.0f} transaksi<extra></extra>", "Day %{x}<br>%{y:,.0f} transactions<extra></extra>"
                ),
            )
        )
        top = d.loc[d.n_tx.idxmax()]
        fig.add_scatter(
            x=[top.day],
            y=[top.n_tx],
            mode="markers",
            hoverinfo="skip",
            marker=dict(size=10, color=T.accent, line=dict(color=T.card, width=2)),
        )
        fig.update_xaxes(title=L("Hari simulasi", "Simulation day"), dtick=5, range=[0.6, d.day.max() + 0.4])
        fig.update_yaxes(tickformat=",.0f", nticks=5, rangemode="tozero")
        show(style(fig, 225, legend=False), "volume")
    with b, card("fraudharian"):
        head(
            L(
                f"Fraud tetap sekitar {num(d.n_fraud.mean())} kasus per hari",
                f"Fraud holds at about {num(d.n_fraud.mean())} cases a day",
            ),
            L(
                f"Paling sedikit {num(d.n_fraud.min())}, paling banyak {num(d.n_fraud.max())}.",
                f"Lowest {num(d.n_fraud.min())}, highest {num(d.n_fraud.max())}.",
            ),
            _all(),
        )
        fig = go.Figure(
            go.Bar(
                x=d.day,
                y=d.n_fraud,
                marker=dict(color=T.fraud, cornerradius=3),
                hovertemplate=L(
                    "Hari ke-%{x}<br>%{y:,.0f} fraud<extra></extra>", "Day %{x}<br>%{y:,.0f} fraud<extra></extra>"
                ),
            )
        )
        fig.update_xaxes(title=L("Hari simulasi", "Simulation day"), dtick=5)
        fig.update_yaxes(nticks=5)
        show(style(fig, 225, legend=False), "fraudharian")


def _types(bt, T):
    d = bt.sort_values("n_tx", ascending=False)
    total = d.n_tx.sum()
    color = dict(zip(d.type, T.cats))
    with card("jenis"):
        head(
            L("Komposisi jenis transaksi", "Transaction type mix"),
            L("Fraud hanya terjadi pada dua dari lima jenis.", "Fraud occurs in only two of the five types."),
            _all(),
        )
        fig = go.Figure(
            go.Pie(
                labels=d.type,
                values=d.n_tx,
                hole=0.66,
                sort=False,
                direction="clockwise",
                marker=dict(colors=[color[t] for t in d.type], line=dict(color=T.card, width=2)),
                textinfo="none",
                hovertemplate=L(
                    "%{label}<br>%{value:,.0f} transaksi<extra></extra>",
                    "%{label}<br>%{value:,.0f} transactions<extra></extra>",
                ),
            )
        )
        fig.add_annotation(
            text=f"<b>{short(total)}</b><br><span style='font-size:11px'>" + L("transaksi</span>", "transactions</span>"),
            showarrow=False,
            font=dict(size=17, color=T.ink),
        )
        style(fig, 165, legend=False)
        fig.update_layout(margin=dict(l=0, r=0, t=4, b=4))
        show(fig, "jenis")
        table(
            [
                [
                    f'<span class="dot" style="background:{color[r.type]}"></span>{esc(r.type)}',
                    pct(r.n_tx / total),
                    pill(f"{num(r.n_fraud)} fraud", "fraud") if r.n_fraud else pill("0 fraud"),
                ]
                for r in d.itertuples()
            ],
            [L("Jenis", "Type"), L("Porsi", "Share"), "Fraud"],
            "lrr",
        )


def _heat(h, T):
    h = h.assign(slot=h.hour_of_day // 4)
    g = h.groupby(["slot", "day"]).agg(n_tx=("n_tx", "sum"), n_fraud=("n_fraud", "sum"))
    rate = (g.n_fraud / g.n_tx * 100).unstack()
    tx, fr = g.n_tx.unstack(), g.n_fraud.unstack()
    # Skala log: fraud rate per blok membentang dari di bawah 0,1% sampai puluhan persen
    z = np.log10(rate.clip(lower=0.03))
    names = [f"{s * 4:02d}–{s * 4 + 4:02d}" for s in rate.index]
    sl = h.groupby("slot").agg(n_tx=("n_tx", "sum"), n_fraud=("n_fraud", "sum"))
    r = sl.n_fraud / sl.n_tx
    worst = int(r.idxmax())
    with card("peta"):
        head(
            L(
                f"Fraud paling menonjol pukul {worst * 4:02d}.00–{worst * 4 + 4:02d}.00",
                f"Fraud stands out most from {worst * 4:02d}:00 to {worst * 4 + 4:02d}:00",
            ),
            L(
                f"Di jam ini <b>{pct(r.max(), 2)}</b> transaksi adalah fraud, dibanding {pct(r.min(), 2)} pada blok jam "
                f"terendah. Warna makin pekat berarti porsi fraud makin besar.",
                f"<b>{pct(r.max(), 2)}</b> of transactions in this block are fraud, against {pct(r.min(), 2)} in the lowest "
                f"block. Stronger color means a larger share of fraud.",
            ),
            _all(),
        )
        ticks = [0.1, 1, 10, 100]
        fig = go.Figure(
            go.Heatmap(
                z=z.values,
                x=list(rate.columns),
                y=names,
                colorscale=T.heat,
                zmin=np.log10(0.03),
                zmax=2,
                xgap=2,
                ygap=2,
                customdata=np.dstack([rate.fillna(0).values, fr.fillna(0).values, tx.fillna(0).values]),
                hovertemplate=L(
                    "Hari ke-%{x}, pukul %{y}<br>Fraud rate %{customdata[0]:.2f}%<br>"
                    "%{customdata[1]:,.0f} fraud dari %{customdata[2]:,.0f} transaksi<extra></extra>",
                    "Day %{x}, hours %{y}<br>Fraud rate %{customdata[0]:.2f}%<br>"
                    "%{customdata[1]:,.0f} fraud of %{customdata[2]:,.0f} transactions<extra></extra>",
                ),
                colorbar=dict(
                    orientation="v",
                    thickness=8,
                    len=1,
                    tickvals=[np.log10(t) for t in ticks],
                    ticktext=[L("0,1%", "0.1%"), "1%", "10%", "100%"],
                    outlinewidth=0,
                    tickfont=dict(size=11, color=T.ink2),
                ),
            )
        )
        fig.update_xaxes(title=L("Hari simulasi", "Simulation day"), dtick=5)
        fig.update_yaxes(autorange="reversed", showgrid=False)
        show(style(fig, 335, legend=False), "peta")


def _tiers(T):
    d = db.risk_tiers().reindex(["Tinggi", "Sedang", "Rendah"]).fillna(0)
    share = d.n_fraud / d.n_fraud.sum()
    work = (d.n_tx["Tinggi"] + d.n_tx["Sedang"]) / d.n_tx.sum()
    caught = share["Tinggi"] + share["Sedang"]
    with card("risiko"):
        head(
            L(
                f"Periksa {pct(work)} transaksi, tangkap {pct(caught)} fraud",
                f"Review {pct(work)} of transactions, catch {pct(caught)} of fraud",
            ),
            L(
                "Kalau analis memeriksa tingkat risiko Tinggi dan Sedang.",
                "If analysts review the High and Medium risk tiers.",
            ),
            _test(),
        )
        fig = go.Figure(
            go.Pie(
                labels=[tr(k) for k in d.index],
                values=d.n_fraud,
                hole=0.66,
                sort=False,
                direction="clockwise",
                marker=dict(colors=[T.risk[k] for k in d.index], line=dict(color=T.card, width=2)),
                textinfo="none",
                hovertemplate=L(
                    "Risiko %{label}<br>%{value:,.0f} fraud<extra></extra>",
                    "%{label} risk<br>%{value:,.0f} fraud<extra></extra>",
                ),
            )
        )
        fig.add_annotation(
            text=f"<b>{num(d.n_fraud.sum())}</b><br><span style='font-size:11px'>fraud</span>",
            showarrow=False,
            font=dict(size=17, color=T.ink),
        )
        style(fig, 200, legend=False)
        fig.update_layout(margin=dict(l=0, r=0, t=4, b=4))
        show(fig, "risiko")
        table(
            [
                [
                    f'<span class="dot" style="background:{T.risk[k]}"></span>{tr(k)}',
                    num(r.n_tx),
                    num(r.n_fraud),
                    pct(share[k]),
                ]
                for k, r in d.iterrows()
            ],
            [L("Risiko", "Risk"), L("Transaksi", "Total"), "Fraud", L("Porsi", "Share")],
            "lrrr",
        )


def _models(mm, best, T):
    names = [m for m in T.models if m in set(mm.model)]
    d = mm.set_index("model").loc[names].sort_values("pr_auc")
    acak = float(d.fraud_test.iloc[-1] / d.n_test.iloc[-1])
    with card("model"):
        head(
            L(f"{MODEL_SHORT[best]} menjadi model terbaik", f"{MODEL_SHORT[best]} is the best model"),
            L(
                f"PR-AUC di data uji. Tebakan acak hanya {num(acak, 4)}.",
                f"PR-AUC on test data. Random guessing scores only {num(acak, 4)}.",
            ),
            _test(),
        )
        fig = go.Figure(
            go.Bar(
                x=d.pr_auc,
                y=[MODEL_SHORT[m] for m in d.index],
                orientation="h",
                marker=dict(color=[T.models[m] for m in d.index], cornerradius=4),
                width=0.58,
                text=[num(v, 3) for v in d.pr_auc],
                textposition="outside",
                textfont=dict(color=T.ink, size=12),
                cliponaxis=False,
                hovertemplate="%{y}<br>PR-AUC %{x:.3f}<extra></extra>",
            )
        )
        fig.update_xaxes(range=[0, d.pr_auc.max() * 1.32], showgrid=False, showticklabels=False, showline=False)
        fig.update_yaxes(showgrid=False)
        show(style(fig, 225, legend=False), "model")


def _top(best, thr, types, steps):
    d = db.alerts(best, thr, tuple(types), tuple(steps), False, 0.0, False, 6)
    with card("teratas"):
        head(
            L("Transaksi dengan skor tertinggi", "Highest-scoring transactions"),
            L(
                f"{int(d.is_fraud.sum())} dari {len(d)} teratas memang fraud. "
                "Daftar lengkap ada di halaman Transaksi Terindikasi.",
                f"{int(d.is_fraud.sum())} of the top {len(d)} are fraud. The full list is on the Flagged Transactions page.",
            ),
            _test(),
        )
        table(
            [
                [
                    esc(r.name_dest),
                    pill(esc(r.type)),
                    short(r.amount),
                    meter(r.skor, num(r.skor, 3)),
                    pill("Fraud", "fraud") if r.is_fraud else pill("Normal"),
                ]
                for r in d.itertuples()
            ],
            [
                L("Akun tujuan", "Recipient"),
                L("Jenis", "Type"),
                L("Nominal", "Amount"),
                L("Skor", "Score"),
                L("Label asli", "True label"),
            ],
            "llrll",
        )


def _quality(dq):
    n_cek = int((dq.status == "cek").sum())  # status "info" dan "dicatat" bukan masalah
    with card("kualitas"):
        head(
            L("Validasi data lolos", "Data validation passed")
            if n_cek == 0
            else L(f"Validasi data: {n_cek} perlu dicek", f"Data validation: {n_cek} to check"),
            L("Diperiksa PySpark sebelum data masuk ke model.", "Checked by PySpark before the data reaches the model."),
            _all(),
        )
        table(
            [
                [
                    f'<span class="wrap">{esc(tr(r.pemeriksaan))}</span>',
                    esc(relocale(str(r.hasil))),
                    pill(esc(tr(r.status)), "ok" if str(r.status).upper() == "OK" else ""),
                ]
                for r in dq.itertuples()
            ],
            [L("Pemeriksaan", "Check"), L("Hasil", "Result"), "Status"],
            "lrr",
            height=262,
        )


def render(mm, best):
    T = current()
    bt, h = db.table("eda_by_type"), db.table("hourly_summary").sort_values("step")
    stats = db.table("eda_amount_stats").set_index("is_fraud")
    flg = db.table("eda_flagged")
    lo, hi, types = db.test_range()
    b = mm.set_index("model").loc[best]

    n_tx, n_fraud = bt.n_tx.sum(), bt.n_fraud.sum()
    amt_all, amt_fraud = bt.total_amount.sum(), bt.fraud_amount.sum()
    flagged = int(flg.loc[(flg.is_fraud == 1) & (flg.is_flagged_fraud == 1), "n_tx"].sum())
    n_alert, acak = b.tp + b.fp, b.fraud_test / b.n_test

    kpis(
        [
            (
                "receipt_long",
                L("Total transaksi", "Total transactions"),
                num(n_tx),
                L(f"{num(len(h))} jam simulasi", f"{num(len(h))} simulated hours"),
            ),
            (
                "gpp_maybe",
                L("Transaksi fraud", "Fraud cases"),
                num(n_fraud),
                L(f"{pct(n_fraud / n_tx, 3)} dari transaksi", f"{pct(n_fraud / n_tx, 3)} of transactions"),
                "fraud",
            ),
            (
                "payments",
                L("Nominal fraud", "Fraud amount"),
                short(amt_fraud),
                L(f"{pct(amt_fraud / amt_all)} total nominal", f"{pct(amt_fraud / amt_all)} of total amount"),
            ),
            (
                "speed",
                f"PR-AUC {MODEL_SHORT[best]}",
                num(b.pr_auc, 3),
                L(f"{num(b.pr_auc / acak)}x tebakan acak", f"{num(b.pr_auc / acak)}x random guessing"),
            ),
            (
                "radar",
                L("Fraud tertangkap", "Fraud caught"),
                pct(b.recall),
                L(f"{num(b.tp)} dari {num(b.fraud_test)} fraud", f"{num(b.tp)} of {num(b.fraud_test)} frauds"),
            ),
            (
                "notifications_active",
                L("Alert yang benar", "Correct alerts"),
                pct(b.precision),
                L(f"{num(b.tp)} dari {num(n_alert)} alert", f"{num(b.tp)} of {num(n_alert)} alerts"),
            ),
        ]
    )
    _daily(h, T)
    c = st.columns([1, 1.75, 1])
    with c[0]:
        _types(bt, T)
    with c[1]:
        _heat(h, T)
    with c[2]:
        _tiers(T)
    c = st.columns([1, 1.45, 1.05])
    with c[0]:
        _models(mm, best, T)
    with c[1]:
        _top(best, float(b.threshold), types, (lo, hi))
    with c[2]:
        _quality(db.table("data_quality"))

    ft = bt[bt.n_fraud > 0].sort_values("n_fraud", ascending=False).type
    facts = [
        (
            "call_split",
            L(
                f"Fraud hanya muncul pada <b>{' dan '.join(ft)}</b>, jadi model dilatih di dua jenis itu.",
                f"Fraud appears only in <b>{' and '.join(ft)}</b>, so the models train on those two types.",
            ),
        ),
        (
            "payments",
            L(
                f"Rata-rata nominal fraud <b>{ratio(stats.loc[1, 'mean_amount'], stats.loc[0, 'mean_amount'])}</b> "
                "transaksi normal.",
                f"The mean fraud amount is <b>{ratio(stats.loc[1, 'mean_amount'], stats.loc[0, 'mean_amount'])}</b> "
                "that of normal transactions.",
            ),
        ),
        (
            "rule",
            L(
                f"Aturan lama isFlaggedFraud hanya menandai <b>{num(flagged)} dari {num(n_fraud)}</b> fraud.",
                f"The old isFlaggedFraud rule flags only <b>{num(flagged)} of {num(n_fraud)}</b> frauds.",
            ),
        ),
        (
            "balance",
            L(
                f"Setiap fraud yang tertangkap disertai <b>{num(b.fp / b.tp if b.tp else 0, 1)} alert palsu</b> "
                "pada threshold bawaan.",
                f"Each fraud caught comes with <b>{num(b.fp / b.tp if b.tp else 0, 1)} false alerts</b> "
                "at the default threshold.",
            ),
        ),
    ]
    html(
        '<div class="strip">'
        + "".join(
            f'<div><span class="ms" style="color:{T.cats[i]}">{n}</span><p>{t}</p></div>' for i, (n, t) in enumerate(facts)
        )
        + "</div>"
    )
