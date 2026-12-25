"""Halaman Tentang Kami: rangkuman README. Angka temuan dibaca dari database, bukan ditulis tangan."""

import streamlit as st

import db
from i18n import L
from theme import MODEL_SHORT, card, head, html, icon, note, num, pct, table

REPO = "https://github.com/gacoanphilia/fp-fraud-batch"
DATASET = "https://www.kaggle.com/datasets/ealaxi/paysim1"
TEAM = [("Dewa Putra Yuda", "5052241012"), ("Shafa Agnia Ramadhani", "5052241029"), ("Najwa Aulia", "5052241035")]


def _list(items):
    html('<ol class="plist">' + "".join(f"<li>{x}</li>" for x in items) + "</ol>")


def _goals():
    with card("tujuan_proyek"):
        head(
            L("Tiga pertanyaan yang dijawab", "Three questions we answer"),
            L(
                "Proyek ini mengolah transaksi mobile money PaySim dengan pipeline batch.",
                "This project processes PaySim mobile money transactions with a batch pipeline.",
            ),
        )
        _list(
            [
                L(
                    "Bagaimana karakteristik transaksi fraud dibandingkan transaksi normal?",
                    "How do fraudulent transactions differ from normal ones?",
                ),
                L(
                    "Bagaimana membangun model deteksi fraud pada data berskala besar?",
                    "How do we build a fraud detection model on large-scale data?",
                ),
                L(
                    "Bagaimana menyajikan hasilnya agar mudah dipantau analis?",
                    "How do we present the results so analysts can monitor them easily?",
                ),
            ]
        )


def _team():
    with card("tim"):
        head(
            L("Tim", "Team"),
            L(
                "Final Project Analisis Big Data, S-1 Sains Data, Gasal 2026/2027.",
                "Big Data Analysis final project, BSc Data Science, odd semester 2026/2027.",
            ),
        )
        table([list(x) for x in TEAM], [L("Nama", "Name"), "NRP"], "lr")
        note(f"{L('Dosen pengampu', 'Lecturer')}: <b>Dr. Muhammad Ahsan, S.Si., M.Si.</b>")


def _findings(mm, best):
    with card("temuan"):
        head(
            L("Temuan utama", "Key findings"),
            L("Dihitung langsung dari hasil pipeline terakhir.", "Computed from the latest pipeline run."),
        )
        if mm is None:
            note(L("Angka muncul setelah pipeline selesai dijalankan.", "Figures appear once the pipeline has run."))
            return
        bt, b = db.table("eda_by_type"), mm.set_index("model").loc[best]
        n, f = bt.n_tx.sum(), bt.n_fraud.sum()
        kinds = L(" dan ", " and ").join(bt[bt.n_fraud > 0].type)
        d = db.risk_tiers().reindex(["Tinggi", "Sedang", "Rendah"]).fillna(0)
        work, hit = 1 - d.n_tx["Rendah"] / d.n_tx.sum(), 1 - d.n_fraud["Rendah"] / d.n_fraud.sum()
        _list(
            [
                L(
                    f"Hanya <b>{num(f)}</b> dari {num(n)} transaksi ({pct(f / n, 3)}) yang fraud, semuanya pada {kinds}.",
                    f"Only <b>{num(f)}</b> of {num(n)} transactions ({pct(f / n, 3)}) are fraud, all in {kinds}.",
                ),
                L(
                    f"{best} menjadi model terbaik dengan PR-AUC <b>{num(b.pr_auc, 3)}</b> di data uji.",
                    f"{best} is the best model, with a test PR-AUC of <b>{num(b.pr_auc, 3)}</b>.",
                ),
                L(
                    f"{MODEL_SHORT[best]} menangkap <b>{num(b.tp)} dari {num(b.fraud_test)}</b> fraud uji dengan {num(b.fp)} alert palsu.",
                    f"{MODEL_SHORT[best]} catches <b>{num(b.tp)} of {num(b.fraud_test)}</b> test frauds with {num(b.fp)} false alerts.",
                ),
                L(
                    f"Memeriksa <b>{pct(work, 2)}</b> transaksi berisiko tinggi dan sedang menangkap <b>{pct(hit)}</b> fraud.",
                    f"Reviewing the <b>{pct(work, 2)}</b> of transactions rated high or medium risk catches <b>{pct(hit)}</b> of fraud.",
                ),
            ]
        )


def _limits():
    with card("batasan"):
        head(L("Keterbatasan", "Limitations"))
        _list(
            [
                L(
                    "PaySim adalah data simulasi, jadi hasilnya belum tentu berlaku pada transaksi nyata.",
                    "PaySim is simulated data, so results may not carry over to real transactions.",
                ),
                L("Sebagian pola jam merupakan artefak simulator.", "Part of the hourly pattern is a simulator artifact."),
                L(
                    "Kolom saldo tidak dipakai karena berisiko membocorkan label.",
                    "Balance columns are excluded because they risk leaking the label.",
                ),
            ]
        )


def _flow():
    steps = [
        ("description", "PaySim CSV", L("Data mentah dari Kaggle", "Raw data from Kaggle")),
        ("bolt", "PySpark", L("Validasi, EDA, dan fitur", "Validation, EDA, and features")),
        ("model_training", "Spark MLlib", L("Latih LR, RF, GBT, lalu beri skor", "Train LR, RF, GBT, then score")),
        ("database", "PostgreSQL", L("Simpan hasil di data warehouse", "Store results in the warehouse")),
        ("dashboard", "Streamlit", L("Sajikan ke analis", "Present to analysts")),
    ]
    with card("alur"):
        head(
            L("Alur kerja", "How it works"),
            L(
                "Airflow menjalankan tahap dari CSV sampai PostgreSQL secara berurutan. Semua layanan berjalan di Docker.",
                "Airflow runs every stage from CSV to PostgreSQL in order. All services run in Docker.",
            ),
        )
        html(
            '<div class="flow">'
            + "".join(f"<div>{icon(i)}<b>{t}</b><small>{s}</small></div>" for i, t, s in steps)
            + "</div>"
        )


def _sources():
    with card("sumber"):
        head(
            L("Sumber dan kode", "Sources and code"),
            L(
                "Data: E. A. Lopez-Rojas, A. Elmir, dan S. Axelsson, EMSS 2016. Claude (Anthropic) dipakai sebagai alat bantu "
                "menyusun kode dan teks. Tim bertanggung jawab atas seluruh isi.",
                "Data: E. A. Lopez-Rojas, A. Elmir, and S. Axelsson, EMSS 2016. Claude (Anthropic) was used to help write code "
                "and text. The team is responsible for all content.",
            ),
        )
        a, b, _ = st.columns([1, 1, 2])
        a.link_button(L("Buka repositori", "Open repository"), REPO, icon=":material/code:", width="stretch")
        b.link_button(L("Buka dataset", "Open dataset"), DATASET, icon=":material/database:", width="stretch")


def render(mm, best):
    a, b = st.columns([1.5, 1])
    with a:
        _goals()
        _findings(mm, best)
    with b:
        _team()
        _limits()
    _flow()
    _sources()
