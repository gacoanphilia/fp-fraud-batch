"""Halaman 3 · Performa Model (Rumusan Masalah 2): seberapa baik model mendeteksi fraud,
dan apa akibat memilih threshold tertentu."""

import plotly.graph_objects as go
import streamlit as st

import db
from i18n import L, tr
from theme import (
    MODEL_SHORT,
    PROB_COL,
    card,
    current,
    esc,
    head,
    kpis,
    mix,
    note,
    num,
    pct,
    pill,
    ratio,
    rgba,
    short,
    show,
    style,
    table,
)

MODELS = list(PROB_COL)  # LR, RF, GBT


def _simulation(T, mm, model, thr, types, steps):
    default = float(mm.loc[mm.model == model, "threshold"].iloc[0])
    m = db.confusion_at(model, thr, tuple(types), tuple(steps))
    tp, fp, fn, tn = m["tp"], m["fp"], m["fn"], m["tn"]
    alerts, n = tp + fp, tp + fp + fn + tn
    prec = tp / alerts if alerts else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    kpis(
        [
            (
                "notifications_active",
                L("Alert yang harus diperiksa", "Alerts to review"),
                num(alerts),
                L(
                    f"± {num(alerts / (steps[1] - steps[0] + 1), 1)} per jam, {pct(alerts / n if n else 0, 2)} transaksi",
                    f"± {num(alerts / (steps[1] - steps[0] + 1), 1)} per hour, {pct(alerts / n if n else 0, 2)} of transactions",
                ),
            ),
            (
                "target",
                "Precision",
                pct(prec),
                L(f"{num(prec * 100)} dari 100 alert benar fraud", f"{num(prec * 100)} of 100 alerts are fraud"),
            ),
            (
                "radar",
                "Recall",
                pct(rec),
                L(f"{num(tp)} dari {num(tp + fn)} fraud tertangkap", f"{num(tp)} of {num(tp + fn)} frauds caught"),
            ),
            (
                "gpp_bad",
                L("Fraud lolos", "Missed fraud"),
                num(fn),
                L(f"nominal {short(m['amt_missed'])}", f"worth {short(m['amt_missed'])}"),
                "fraud",
            ),
        ]
    )

    a, b, c = st.columns([1, 1.4, 1.4])
    with a, card("cm"):
        head(
            "Confusion matrix",
            L(
                f"Satu fraud tertangkap disertai <b>{num(fp / tp, 1)}</b> alert palsu.",
                f"Each fraud caught comes with <b>{num(fp / tp, 1)}</b> false alerts.",
            )
            if tp
            else L("Belum ada fraud tertangkap. Turunkan threshold.", "No fraud caught yet. Lower the threshold."),
            L("Data uji", "Test data"),
        )
        cells = [
            [(tp, L("Tertangkap", "Caught")), (fn, L("Fraud lolos", "Missed fraud"))],
            [(fp, L("Alert palsu", "False alerts")), (tn, "Normal")],
        ]
        fig = go.Figure(
            go.Heatmap(
                z=[[3, 2], [1, 0]],
                x=["Fraud", "Normal"],
                y=["Fraud", "Normal"],
                showscale=False,
                xgap=4,
                ygap=4,
                zmin=0,
                zmax=3,
                colorscale=[
                    [0, T.card2],
                    [1 / 3, mix(T.card, T.fraud, 0.16)],
                    [2 / 3, mix(T.card, T.fraud, 0.34)],
                    [1, mix(T.card, T.accent, 0.42)],
                ],
                text=[[f"<b>{num(v)}</b><br><span style='font-size:11px'>{t}</span>" for v, t in r] for r in cells],
                texttemplate="%{text}",
                textfont=dict(size=15, color=T.ink),
                hoverinfo="skip",
            )
        )
        fig.update_yaxes(autorange="reversed", title=L("Label asli", "True label"), showgrid=False, tickangle=-90)
        fig.update_xaxes(side="bottom", title=L("Prediksi model", "Model prediction"), showline=False)
        show(style(fig, 255, legend=False), "cm")

    tt = db.table("threshold_table")
    tt = tt[tt.model == model].sort_values("threshold")
    with b, card("thr"):
        head(
            L("Threshold naik: precision naik, recall turun", "Higher threshold: more precision, less recall"),
            L(
                f"Garis tegak = pilihan sekarang ({num(thr, 3)}). Bawaan model {num(default, 3)}.",
                f"Vertical line = current choice ({num(thr, 3)}). Model default {num(default, 3)}.",
            ),
            L("Data uji", "Test data"),
        )
        fig = go.Figure()
        for col, name, color in (("precision", "Precision", T.cats[1]), ("recall", "Recall", T.cats[2])):
            fig.add_scatter(
                x=tt.threshold.astype(float),
                y=tt[col],
                mode="lines",
                name=name,
                line=dict(color=color, width=2.2),
                hovertemplate=name + " %{y:.1%}<extra></extra>",
            )
        fig.add_vline(x=thr, line=dict(color=T.ink2, width=1.2))
        fig.update_xaxes(title="Threshold", range=[0, 1], hoverformat=".3f")
        fig.update_yaxes(range=[0, 1.03], tickformat=".0%", nticks=6)
        fig.update_layout(hovermode="x unified")
        show(style(fig, 255), "thr")

    pr = db.table("pr_curve")
    with c, card("pr"):
        head(
            L("Kurva precision-recall tiga model", "Precision-recall curves of the three models"),
            L(
                f"Makin ke kanan atas makin baik. Titik = posisi {MODEL_SHORT[model]} pada threshold sekarang.",
                f"Closer to the top right is better. Dot = {MODEL_SHORT[model]} at the current threshold.",
            ),
            L("Data uji", "Test data"),
        )
        fig = go.Figure()
        for name in sorted(MODELS, key=lambda x: x == model):  # model terpilih digambar paling atas
            d = pr[pr.model == name].sort_values("recall")
            fig.add_scatter(
                x=d.recall,
                y=d.precision,
                mode="lines",
                name=MODEL_SHORT[name],
                line=dict(color=T.models[name], width=2.6 if name == model else 1.5),
                opacity=1 if name == model else 0.7,
                hovertemplate=MODEL_SHORT[name] + "<br>recall %{x:.1%}<br>precision %{y:.1%}<extra></extra>",
            )
        if alerts:
            fig.add_scatter(
                x=[rec],
                y=[prec],
                mode="markers",
                showlegend=False,
                marker=dict(size=12, color=T.models[model], line=dict(color=T.ink, width=2)),
                hovertemplate=L(
                    "Threshold sekarang<br>recall %{x:.1%}<br>precision %{y:.1%}<extra></extra>",
                    "Current threshold<br>recall %{x:.1%}<br>precision %{y:.1%}<extra></extra>",
                ),
            )
        fig.update_xaxes(title="Recall", range=[0, 1.02], tickformat=".0%")
        fig.update_yaxes(title="Precision", range=[0, 1.03], tickformat=".0%", nticks=6)
        show(style(fig, 255), "pr")
    note(
        L(
            "Kartu angka dan confusion matrix mengikuti semua filter di atas. Dua kurva memakai seluruh data uji.",
            "The figures and confusion matrix follow all filters above. The two curves use the full test data.",
        )
    )


def _comparison(T, mm):
    cls = mm[mm.model.isin(MODELS)].set_index("model").loc[MODELS]
    best = cls[cls.is_best].index[0] if cls.is_best.any() else cls.valid_pr_auc.idxmax()
    acak = cls.fraud_test.iloc[0] / cls.n_test.iloc[0]
    b = cls.loc[best]
    d = mm.set_index("model").loc[MODELS + [x for x in mm.model if x not in MODELS]].sort_values("pr_auc", ascending=False)
    with card("banding"):
        head(
            L(f"{best} paling baik memisahkan fraud", f"{best} separates fraud best"),
            L(
                f"PR-AUC <b>{num(b.pr_auc, 3)}</b>, {ratio(b.pr_auc, acak)} tebakan acak ({num(acak, 4)}). Model dipilih dari "
                f"PR-AUC data validasi, bukan data uji, supaya angka uji tetap jujur.",
                f"PR-AUC <b>{num(b.pr_auc, 3)}</b>, {ratio(b.pr_auc, acak)} random guessing ({num(acak, 4)}). The model is chosen "
                f"on validation PR-AUC, not test data, so the test figures stay honest.",
            ),
            L("Data uji", "Test data"),
        )

        def f(v, k=3):
            return "–" if v is None or v != v else num(float(v), k)

        rows = []
        for name, r in d.iterrows():
            w = float(r.pr_auc) / float(d.pr_auc.max()) * 100
            bar = (
                f'<span class="meter" style="width:56px"><i style="width:{w:.1f}%;background:{T.models[name]}"></i></span>'
                f'<span class="mtx">{f(r.pr_auc)}</span>'
            )
            rows.append(
                [
                    f'<span class="dot" style="background:{T.models[name]}"></span>{esc(tr(name))} '
                    + (pill(L("terbaik", "best"), "ok") if name == best else ""),
                    bar,
                    f(r.valid_pr_auc),
                    f(r.roc_auc),
                    f(r.threshold),
                    pct(r.precision),
                    pct(r.recall),
                    f(r.f1),
                ]
            )
        table(
            rows,
            [
                "Model",
                L("PR-AUC uji", "Test PR-AUC"),
                L("Validasi", "Validation"),
                "ROC-AUC",
                "Threshold",
                "Precision",
                "Recall",
                "F1",
            ],
            "llrrrrrr",
        )
        note(
            L(
                f'Precision, recall, dan F1 memakai threshold bawaan tiap model. Akurasi tidak dipakai: menebak "normal" untuk '
                f"semua transaksi pun sudah {pct(1 - acak, 2)} akurat.",
                f'Precision, recall, and F1 use each model\'s default threshold. Accuracy is not used: guessing "normal" for '
                f"every transaction is already {pct(1 - acak, 2)} accurate.",
            )
        )


def _importance(T, model):
    fi = db.table("feature_importance")
    d = fi[fi.model == model].sort_values("importance")
    if d.empty:
        return
    with card("fitur"):
        head(
            L(f"Fitur paling berpengaruh: {d.iloc[-1].feature}", f"Most influential feature: {tr(d.iloc[-1].feature)}"),
            L(f"Kepentingan relatif di {model}", f"Relative importance in {model}")
            + (L(" (|koefisien| dinormalkan).", " (normalized |coefficients|).") if model == MODELS[0] else "."),
            L("Data latih", "Training data"),
        )
        fig = go.Figure(
            go.Bar(
                x=d.importance,
                y=[tr(f) for f in d.feature],
                orientation="h",
                width=0.6,
                marker=dict(
                    color=[T.models[model] if i == len(d) - 1 else rgba(T.models[model], 0.45) for i in range(len(d))],
                    cornerradius=4,
                ),
                text=[num(v, 2) for v in d.importance],
                textposition="outside",
                textfont=dict(color=T.ink2, size=11),
                cliponaxis=False,
                hovertemplate="%{y}: %{x:.3f}<extra></extra>",
            )
        )
        fig.update_xaxes(range=[0, d.importance.max() * 1.15], showticklabels=False, showline=False)
        fig.update_yaxes(showgrid=False)
        show(style(fig, 30 + 28 * len(d), legend=False), "fitur")


def render(model, thr, types, steps):
    T, mm = current(), db.table("model_metrics")
    _simulation(T, mm, model, thr, types, steps)
    a, b = st.columns([1.95, 1])
    with a:
        _comparison(T, mm)
    with b:
        _importance(T, model)
