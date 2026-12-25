"""Halaman 4 · Transaksi Terindikasi (Rumusan Masalah 3): daftar kerja analis."""

import plotly.graph_objects as go
import streamlit as st

import db
from i18n import L, lang, tr
from theme import MODEL_SHORT, card, current, esc, head, kpis, meter, note, num, pct, pill, short, show, style, table

SHOW_LIMIT = 200  # baris yang ditampilkan di tabel
EXPORT_LIMIT = 100_000  # baris maksimum untuk unduhan CSV
SORTS = {
    "skor": ("Skor tertinggi", "Highest score"),
    "nominal": ("Nominal terbesar", "Largest amount"),
    "step": ("Waktu terbaru", "Most recent"),
}  # kolom: (label Indonesia, label Inggris); semua menurun
CSV_EN = {
    "hari": "day",
    "jam": "hour",
    "jenis": "type",
    "nominal": "amount",
    "akun_asal": "sender",
    "akun_tujuan": "recipient",
    "riwayat_tujuan": "recipient_history",
    "dest_is_new": "recipient_is_new",
    "skor": "score",
    "risiko": "risk",
    "label_fraud": "true_label",
    "ditandai_aturan": "flagged_by_rule",
}


def _workload(T, by):
    top = by.loc[by.alert.idxmax()]
    with card("beban"):
        head(
            L(
                f"Rata-rata {num(by.alert.mean(), 1)} alert risiko tinggi per jam",
                f"{num(by.alert.mean(), 1)} high-risk alerts per hour on average",
            ),
            L(
                f"Paling banyak <b>{num(top.alert)}</b> di step {int(top.step)} (hari ke-{int((top.step - 1) // 24 + 1)}, "
                f"pukul {int((top.step - 1) % 24):02d}.00). Berguna untuk memperkirakan jumlah analis.",
                f"Peak of <b>{num(top.alert)}</b> at step {int(top.step)} (day {int((top.step - 1) // 24 + 1)}, "
                f"{int((top.step - 1) % 24):02d}:00). Useful for estimating how many analysts are needed.",
            ),
            L("Data uji", "Test data"),
        )
        fig = go.Figure()
        for y, name, col in (
            (by.alert_benar, L("Alert benar (fraud)", "Correct alerts (fraud)"), T.fraud),
            (by.alert - by.alert_benar, L("Alert palsu", "False alerts"), T.normal),
        ):
            fig.add_bar(
                x=by.step,
                y=y,
                name=name,
                marker_color=col,
                hovertemplate="Step %{x}<br>" + name + ": %{y:,.0f}<extra></extra>",
            )
        fig.update_layout(barmode="stack", bargap=0.18)
        fig.update_xaxes(title=L("Step (jam ke-)", "Step (hour)"))
        fig.update_yaxes(nticks=5)
        show(style(fig, 290), "beban")


def _accounts(df):
    top = (
        df.groupby("akun_tujuan")
        .agg(alert=("skor", "size"), nominal=("nominal", "sum"))
        .sort_values(["alert", "nominal"], ascending=False)
        .head(7)
        .reset_index()
    )
    single = top.alert.max() <= 1
    with card("akun"):
        head(
            L("Akun tujuan dengan alert terbanyak", "Recipients with the most alerts"),
            L(
                "Tiap alert menuju akun berbeda, jadi diurutkan menurut nominal.",
                "Every alert goes to a different account, so they are sorted by amount.",
            )
            if single
            else L(
                "Akun yang berulang layak didahulukan: bisa jadi akun penampung.",
                "Check repeated accounts first: they may be mule accounts.",
            ),
            L("Data uji", "Test data"),
        )
        table(
            [[esc(r.akun_tujuan), num(r.alert), short(r.nominal)] for r in top.itertuples()],
            [L("Akun tujuan", "Recipient"), "Alert", L("Nominal", "Amount")],
            "lrr",
        )


def _list(df, model, thr):
    with card("daftar"):
        a, b, c = st.columns([2.2, 1, 1], vertical_alignment="bottom")
        cari = (
            b.text_input(L("Cari akun", "Search account"), key="f_cari", placeholder=L("mis. C123", "e.g. C123"))
            .strip()
            .upper()
        )
        urut = c.selectbox(L("Urutkan", "Sort by"), list(SORTS), key="f_urut", format_func=lambda k: L(*SORTS[k]))
        if cari:
            df = df[df.akun_asal.str.contains(cari, regex=False) | df.akun_tujuan.str.contains(cari, regex=False)]
        df = df.sort_values(urut, ascending=False, kind="stable")
        view = df.head(SHOW_LIMIT)
        with a:
            head(
                L("Daftar periksa", "Review list"),
                L(
                    f"Menampilkan <b>{num(len(view))}</b> dari {num(len(df))} transaksi. Selengkapnya ada di CSV.",
                    f"Showing <b>{num(len(view))}</b> of {num(len(df))} transactions. The CSV has the full list.",
                ),
            )
        if df.empty:
            note(L("Tidak ada akun yang cocok dengan pencarian ini.", "No account matches this search."))
            return
        table(
            [
                [
                    L(f"Hari {r.hari}, {r.jam:02d}.00", f"Day {r.hari}, {r.jam:02d}:00"),
                    pill(esc(r.jenis)),
                    num(r.nominal),
                    esc(r.akun_asal),
                    esc(r.akun_tujuan),
                    L("Baru", "New")
                    if r.dest_is_new
                    else L(f"{num(r.riwayat_tujuan)}x menerima", f"received {num(r.riwayat_tujuan)}x"),
                    meter(r.skor, num(r.skor, 3)),
                    pill(tr(r.risiko), "fraud" if r.risiko == "Tinggi" else ""),
                    pill("Fraud", "fraud") if r.label_fraud == "Fraud" else pill("Normal"),
                ]
                for r in view.itertuples()
            ],
            [
                L("Waktu", "Time"),
                L("Jenis", "Type"),
                L("Nominal", "Amount"),
                L("Akun asal", "Sender"),
                L("Akun tujuan", "Recipient"),
                L("Riwayat tujuan", "Recipient history"),
                L("Skor", "Score"),
                L("Risiko", "Risk"),
                L("Label asli", "True label"),
            ],
            "llrllllll",
            height=460,
        )
        a, b = st.columns([1, 2.6], vertical_alignment="center")
        a.download_button(
            L(f"Unduh CSV ({num(len(df))} baris)", f"Download CSV ({num(len(df))} rows)"),
            _csv(df),
            width="stretch",
            icon=":material/download:",
            mime="text/csv",
            file_name=f"{L('transaksi_terindikasi', 'flagged_transactions')}_{MODEL_SHORT[model]}_t{thr:.3f}.csv",
        )
        with b:
            note(
                L(
                    "Label asli hanya untuk evaluasi. Di sistem nyata, label baru diketahui setelah investigasi.",
                    "True labels are for evaluation only. In a real system they are known only after investigation.",
                )
                + (
                    L(
                        f" Unduhan dibatasi {num(EXPORT_LIMIT)} baris berskor tertinggi.",
                        f" The download is limited to the {num(EXPORT_LIMIT)} highest-scoring rows.",
                    )
                    if len(df) >= EXPORT_LIMIT
                    else ""
                )
            )


def _csv(df):
    if lang() == "en":
        df = df.assign(risiko=df.risiko.map(tr), ditandai_aturan=df.ditandai_aturan.map({"Ya": "Yes", "Tidak": "No"}))
        df = df.rename(columns=CSV_EN)
    return df.to_csv(index=False).encode("utf-8")


def render(model, thr, types, steps):
    T = current()
    with card("saring"):
        a, b, c = st.columns([1.1, 1.1, 1.4], vertical_alignment="bottom", gap="medium")
        min_amount = float(
            a.number_input(L("Nominal minimum", "Minimum amount"), min_value=0, step=100_000, format="%d", key="f_min")
        )
        medium = b.toggle(
            L("Sertakan risiko sedang", "Include medium risk"),
            key="f_sedang",
            help=L(
                f"Tinggi: skor ≥ {num(thr, 3)}. Sedang: skor ≥ {num(thr / 2, 3)} (setengah threshold).",
                f"High: score ≥ {num(thr, 3)}. Medium: score ≥ {num(thr / 2, 3)} (half the threshold).",
            ),
        )
        only_new = c.toggle(L("Hanya akun tujuan baru", "New recipients only"), key="f_baru")
    args = (model, thr, tuple(types), tuple(steps))
    s = db.alert_summary(*args, medium, min_amount, only_new)
    if s["n"] == 0:
        st.info(
            L(
                "Tidak ada transaksi yang memenuhi filter ini. Coba turunkan threshold atau nominal minimum.",
                "No transactions match these filters. Try lowering the threshold or minimum amount.",
            )
        )
        return
    kpis(
        [
            (
                "policy_alert",
                L("Transaksi terindikasi", "Flagged transactions"),
                num(s["n"]),
                L(f"{num(s['n_high'])} di antaranya risiko tinggi", f"{num(s['n_high'])} of them high risk"),
            ),
            (
                "gpp_bad",
                L("Terbukti fraud", "Confirmed fraud"),
                num(s["n_fraud"]),
                L(f"{pct(s['n_fraud'] / s['n'])} dari daftar", f"{pct(s['n_fraud'] / s['n'])} of the list"),
                "fraud",
            ),
            (
                "payments",
                L("Total nominal", "Total amount"),
                short(s["amount"]),
                L(
                    f"rata-rata {short(s['amount'] / s['n'])} per transaksi",
                    f"average {short(s['amount'] / s['n'])} per transaction",
                ),
            ),
            (
                "person_add",
                L("Ke akun tujuan baru", "To new recipients"),
                pct(s["share_new_dest"], 0),
                L(f"{num(s['n_dest'])} akun tujuan berbeda", f"{num(s['n_dest'])} different recipients"),
            ),
        ]
    )
    df = db.alerts(*args, medium, min_amount, only_new, EXPORT_LIMIT)
    df = df.rename(
        columns={
            "type": "jenis",
            "amount": "nominal",
            "name_orig": "akun_asal",
            "name_dest": "akun_tujuan",
            "dest_prior_count": "riwayat_tujuan",
            "is_fraud": "label_fraud",
            "is_flagged_fraud": "ditandai_aturan",
        }
    )
    df["label_fraud"] = df.label_fraud.map({1: "Fraud", 0: "Normal"})
    df["ditandai_aturan"] = df.ditandai_aturan.map({1: "Ya", 0: "Tidak"})
    df["nominal"] = df.nominal.round(0)

    a, b = st.columns([2.3, 1])
    with a:
        _workload(T, db.alerts_by_step(*args, min_amount, only_new))
    with b:
        _accounts(df)
    _list(df, model, thr)
