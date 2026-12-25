"""Halaman 3 · Performa Model (Rumusan Masalah 2): seberapa baik model mendeteksi fraud,
dan apa akibat memilih threshold tertentu."""
import plotly.graph_objects as go
import streamlit as st

import db
from theme import (MODEL_SHORT, card, current, esc, head, kpis, mix, note, num, pct, pill, ratio, rgba, short, show,
                   style, table)

MODELS = ["Logistic Regression", "Random Forest", "Gradient-Boosted Trees"]


def _simulation(T, mm, model, thr, types, steps):
    default = float(mm.loc[mm.model == model, "threshold"].iloc[0])
    m = db.confusion_at(model, thr, tuple(types), tuple(steps))
    tp, fp, fn, tn = m["tp"], m["fp"], m["fn"], m["tn"]
    alerts, n = tp + fp, tp + fp + fn + tn
    prec = tp / alerts if alerts else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    kpis([
        ("notifications_active", "Alert yang harus diperiksa", num(alerts),
         f"± {num(alerts / (steps[1] - steps[0] + 1), 1)} per jam, {pct(alerts / n if n else 0, 2)} transaksi"),
        ("target", "Precision", pct(prec), f"{num(prec * 100)} dari 100 alert benar fraud"),
        ("radar", "Recall", pct(rec), f"{num(tp)} dari {num(tp + fn)} fraud tertangkap"),
        ("gpp_bad", "Fraud lolos", num(fn), f"nominal {short(m['amt_missed'])}", "fraud"),
    ])

    a, b, c = st.columns([1, 1.4, 1.4])
    with a, card("cm"):
        head("Confusion matrix", f"Satu fraud tertangkap disertai <b>{num(fp / tp, 1)}</b> alert palsu." if tp
             else "Belum ada fraud tertangkap. Turunkan threshold.", "Data uji")
        cells = [[(tp, "Tertangkap"), (fn, "Fraud lolos")], [(fp, "Alert palsu"), (tn, "Normal")]]
        fig = go.Figure(go.Heatmap(
            z=[[3, 2], [1, 0]], x=["Fraud", "Normal"], y=["Fraud", "Normal"], showscale=False, xgap=4, ygap=4, zmin=0, zmax=3,
            colorscale=[[0, T.card2], [1 / 3, mix(T.card, T.fraud, .16)], [2 / 3, mix(T.card, T.fraud, .34)],
                        [1, mix(T.card, T.accent, .42)]],
            text=[[f"<b>{num(v)}</b><br><span style='font-size:11px'>{t}</span>" for v, t in r] for r in cells],
            texttemplate="%{text}", textfont=dict(size=15, color=T.ink), hoverinfo="skip"))
        fig.update_yaxes(autorange="reversed", title="Label asli", showgrid=False, tickangle=-90)
        fig.update_xaxes(side="bottom", title="Prediksi model", showline=False)
        show(style(fig, 255, legend=False), "cm")

    tt = db.table("threshold_table")
    tt = tt[tt.model == model].sort_values("threshold")
    with b, card("thr"):
        head("Threshold naik: precision naik, recall turun",
             f"Garis tegak = pilihan sekarang ({num(thr, 3)}). Bawaan model {num(default, 3)}.", "Data uji")
        fig = go.Figure()
        for col, name, color in (("precision", "Precision", T.cats[1]), ("recall", "Recall", T.cats[2])):
            fig.add_scatter(x=tt.threshold.astype(float), y=tt[col], mode="lines", name=name, line=dict(color=color, width=2.2),
                            hovertemplate=name + " %{y:.1%}<extra></extra>")
        fig.add_vline(x=thr, line=dict(color=T.ink2, width=1.2))
        fig.update_xaxes(title="Threshold", range=[0, 1], hoverformat=".3f")
        fig.update_yaxes(range=[0, 1.03], tickformat=".0%", nticks=6)
        fig.update_layout(hovermode="x unified")
        show(style(fig, 255), "thr")

    pr = db.table("pr_curve")
    with c, card("pr"):
        head("Kurva precision-recall tiga model",
             f"Makin ke kanan atas makin baik. Titik = posisi {MODEL_SHORT[model]} pada threshold sekarang.", "Data uji")
        fig = go.Figure()
        for name in sorted(MODELS, key=lambda x: x == model):  # model terpilih digambar paling atas
            d = pr[pr.model == name].sort_values("recall")
            fig.add_scatter(x=d.recall, y=d.precision, mode="lines", name=MODEL_SHORT[name],
                            line=dict(color=T.models[name], width=2.6 if name == model else 1.5),
                            opacity=1 if name == model else 0.7,
                            hovertemplate=MODEL_SHORT[name] + "<br>recall %{x:.1%}<br>precision %{y:.1%}<extra></extra>")
        if alerts:
            fig.add_scatter(x=[rec], y=[prec], mode="markers", showlegend=False,
                            marker=dict(size=12, color=T.models[model], line=dict(color=T.ink, width=2)),
                            hovertemplate="Threshold sekarang<br>recall %{x:.1%}<br>precision %{y:.1%}<extra></extra>")
        fig.update_xaxes(title="Recall", range=[0, 1.02], tickformat=".0%")
        fig.update_yaxes(title="Precision", range=[0, 1.03], tickformat=".0%", nticks=6)
        show(style(fig, 255), "pr")
    note("Kartu angka dan confusion matrix mengikuti semua filter di atas. Dua kurva memakai seluruh data uji.")


def _comparison(T, mm):
    cls = mm[mm.model.isin(MODELS)].set_index("model").loc[MODELS]
    best = cls[cls.is_best].index[0] if cls.is_best.any() else cls.valid_pr_auc.idxmax()
    acak = cls.fraud_test.iloc[0] / cls.n_test.iloc[0]
    b = cls.loc[best]
    d = mm.set_index("model").loc[MODELS + [x for x in mm.model if x not in MODELS]].sort_values("pr_auc", ascending=False)
    with card("banding"):
        head(f"{best} paling baik memisahkan fraud",
             f"PR-AUC <b>{num(b.pr_auc, 3)}</b>, {ratio(b.pr_auc, acak)} tebakan acak ({num(acak, 4)}). Model dipilih dari "
             f"PR-AUC data validasi, bukan data uji, supaya angka uji tetap jujur.", "Data uji")

        def f(v, k=3):
            return "–" if v is None or v != v else num(float(v), k)
        rows = []
        for name, r in d.iterrows():
            w = float(r.pr_auc) / float(d.pr_auc.max()) * 100
            bar = (f'<span class="meter" style="width:56px"><i style="width:{w:.1f}%;background:{T.models[name]}"></i></span>'
                   f'<span class="mtx">{f(r.pr_auc)}</span>')
            rows.append([f'<span class="dot" style="background:{T.models[name]}"></span>{esc(name)} '
                         + (pill("terbaik", "ok") if name == best else ""),
                         bar, f(r.valid_pr_auc), f(r.roc_auc), f(r.threshold), pct(r.precision), pct(r.recall), f(r.f1)])
        table(rows, ["Model", "PR-AUC uji", "Validasi", "ROC-AUC", "Threshold", "Precision", "Recall", "F1"],
              "llrrrrrr")
        note(f'Precision, recall, dan F1 memakai threshold bawaan tiap model. Akurasi tidak dipakai: menebak "normal" untuk '
             f'semua transaksi pun sudah {pct(1 - acak, 2)} akurat.')


def _importance(T, model):
    fi = db.table("feature_importance")
    d = fi[fi.model == model].sort_values("importance")
    if d.empty:
        return
    with card("fitur"):
        head(f"Fitur paling berpengaruh: {d.iloc[-1].feature}",
             f"Kepentingan relatif di {model}" + (" (|koefisien| dinormalkan)." if model == MODELS[0] else "."), "Data latih")
        fig = go.Figure(go.Bar(
            x=d.importance, y=d.feature, orientation="h", width=0.6,
            marker=dict(color=[T.models[model] if i == len(d) - 1 else rgba(T.models[model], 0.45) for i in range(len(d))],
                        cornerradius=4),
            text=[num(v, 2) for v in d.importance], textposition="outside", textfont=dict(color=T.ink2, size=11),
            cliponaxis=False, hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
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
