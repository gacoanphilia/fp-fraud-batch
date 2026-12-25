"""Koneksi ke PostgreSQL (fraud_warehouse) dan semua query dashboard.

Dashboard hanya MEMBACA tabel hasil pipeline. Query berat (data uji ~750 rb baris)
dihitung di PostgreSQL dengan agregasi, bukan ditarik utuh ke pandas.
"""
import os

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

from i18n import L
from theme import PROB_COL

CACHE_TTL = 300  # detik; hasil query disimpan 5 menit

def _cfg(key: str, default: str = "") -> str:
    """Baca dari st.secrets (Streamlit Cloud), lalu dari environment (Docker/lokal)."""
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return _cfg(key, default)

@st.cache_resource
def engine():
    url = "postgresql+psycopg2://{u}:{p}@{h}:{port}/{db}".format(
        u=_cfg("PG_USER", "de_user"),
        p=_cfg("PG_PASSWORD", ""),
        h=_cfg("PG_HOST", "localhost"),
        port=_cfg("PG_PORT", "5433"),
        db=_cfg("PG_DB", "fraud_warehouse"),
    )
    sslmode = _cfg("PG_SSLMODE")  # "require" untuk Neon
    return create_engine(url, pool_pre_ping=True, connect_args={"sslmode": sslmode} if sslmode else {})


def q(sql: str, **params) -> pd.DataFrame:
    with engine().connect() as c:
        return pd.read_sql(text(sql), c, params=params)


@st.cache_data(ttl=CACHE_TTL)
def table(name: str) -> pd.DataFrame:
    """Tabel kecil hasil pipeline (EDA, metrik, kurva) dibaca utuh."""
    allowed = {"eda_by_type", "eda_by_hour", "eda_amount_bins", "eda_amount_stats", "eda_flagged",
               "eda_dest_new", "data_quality", "hourly_summary", "model_metrics",
               "threshold_table", "pr_curve", "feature_importance"}
    if name not in allowed:
        raise ValueError(name)
    return q(f"SELECT * FROM {name}")


def pipeline_status() -> tuple[bool, str]:
    """(siap, pesan). Siap = tabel ada dan sudah berisi hasil DAG."""
    try:
        n = q("SELECT (SELECT COUNT(*) FROM model_metrics) AS m, (SELECT COUNT(*) FROM trx_scored) AS t")
    except Exception as e:  # database belum hidup / tabel belum dibuat
        where = f"{_cfg('PG_HOST', 'localhost')}:{_cfg('PG_PORT', '5433')}/{_cfg('PG_DB', 'fraud_warehouse')}"
        first = str(e).strip().splitlines()[0][:160]
        return False, L(f"Belum bisa membaca database {where}. Pastikan container fp-target-postgres berjalan. Detail: {first}",
                        f"Cannot read the database at {where}. Make sure the fp-target-postgres container is running. Details: {first}")
    if int(n.m[0]) == 0 or int(n.t[0]) == 0:
        return False, L("Tabel sudah ada, tetapi masih kosong. Jalankan DAG paysim_fraud_batch_pipeline di Airflow dulu.",
                        "The tables exist but are still empty. Run the paysim_fraud_batch_pipeline DAG in Airflow first.")
    return True, ""


@st.cache_data(ttl=CACHE_TTL)
def test_range() -> tuple[int, int, list[str]]:
    r = q("SELECT MIN(step) AS a, MAX(step) AS b FROM trx_scored")
    types = q("SELECT DISTINCT type FROM trx_scored ORDER BY type").type.tolist()
    return int(r.a[0]), int(r.b[0]), types


def _where(types, step_range, min_amount: float = 0, only_new: bool = False):
    w = "type = ANY(:types) AND step BETWEEN :s0 AND :s1"
    p = dict(types=list(types), s0=int(step_range[0]), s1=int(step_range[1]))
    if min_amount > 0:
        w += " AND amount >= :amin"
        p["amin"] = float(min_amount)
    if only_new:
        w += " AND dest_is_new = 1"
    return w, p


@st.cache_data(ttl=CACHE_TTL)
def risk_tiers() -> pd.DataFrame:
    """Jumlah transaksi dan fraud per tingkat risiko (model terbaik, threshold bawaan)."""
    return q("SELECT risk_label, n_tx, n_fraud FROM v_risk_summary").set_index("risk_label").astype(float)


@st.cache_data(ttl=CACHE_TTL)
def confusion_at(model: str, thr: float, types: tuple, step_range: tuple) -> dict:
    """TP/FP/FN/TN + nominal pada threshold tertentu, dihitung langsung dari data uji yang difilter."""
    col = PROB_COL[model]
    w, p = _where(types, step_range)
    df = q(f"""
        SELECT
          COUNT(*) FILTER (WHERE {col} >= :t AND is_fraud = 1) AS tp,
          COUNT(*) FILTER (WHERE {col} >= :t AND is_fraud = 0) AS fp,
          COUNT(*) FILTER (WHERE {col} <  :t AND is_fraud = 1) AS fn,
          COUNT(*) FILTER (WHERE {col} <  :t AND is_fraud = 0) AS tn,
          COALESCE(SUM(amount) FILTER (WHERE {col} >= :t AND is_fraud = 1), 0) AS amt_caught,
          COALESCE(SUM(amount) FILTER (WHERE {col} <  :t AND is_fraud = 1), 0) AS amt_missed,
          COUNT(*) FILTER (WHERE is_flagged_fraud = 1 AND is_fraud = 1) AS flag_tp
        FROM trx_scored WHERE {w}
    """, t=float(thr), **p)
    return {k: float(v) for k, v in df.iloc[0].items()}


@st.cache_data(ttl=CACHE_TTL)
def alerts(model: str, thr: float, types: tuple, step_range: tuple, include_medium: bool,
           min_amount: float, only_new: bool, limit: int) -> pd.DataFrame:
    """Transaksi berisiko (skor >= threshold; opsional >= threshold/2), urut skor tertinggi."""
    col = PROB_COL[model]
    w, p = _where(types, step_range, min_amount, only_new)
    cutoff = thr / 2 if include_medium else thr
    return q(f"""
        SELECT step, ((step - 1) / 24 + 1) AS hari, hour_of_day AS jam, type, amount,
               name_orig, name_dest, dest_prior_count, dest_is_new, {col} AS skor,
               CASE WHEN {col} >= :t THEN 'Tinggi' ELSE 'Sedang' END AS risiko,
               is_fraud, is_flagged_fraud
        FROM trx_scored
        WHERE {w} AND {col} >= :cut
        ORDER BY {col} DESC
        LIMIT :lim
    """, t=float(thr), cut=float(cutoff), lim=int(limit), **p)


@st.cache_data(ttl=CACHE_TTL)
def alert_summary(model: str, thr: float, types: tuple, step_range: tuple, include_medium: bool,
                  min_amount: float, only_new: bool) -> dict:
    col = PROB_COL[model]
    w, p = _where(types, step_range, min_amount, only_new)
    cutoff = thr / 2 if include_medium else thr
    df = q(f"""
        SELECT COUNT(*) AS n,
               COUNT(*) FILTER (WHERE {col} >= :t) AS n_high,
               COALESCE(SUM(is_fraud), 0) AS n_fraud,
               COALESCE(SUM(amount), 0) AS amount,
               COALESCE(AVG(dest_is_new::float), 0) AS share_new_dest,
               COUNT(DISTINCT name_dest) AS n_dest
        FROM trx_scored
        WHERE {w} AND {col} >= :cut
    """, t=float(thr), cut=float(cutoff), **p)
    return {k: float(v) for k, v in df.iloc[0].items()}


@st.cache_data(ttl=CACHE_TTL)
def alerts_by_step(model: str, thr: float, types: tuple, step_range: tuple, min_amount: float,
                   only_new: bool) -> pd.DataFrame:
    """Jumlah alert per jam (step) vs fraud sebenarnya -> beban kerja analis per jam."""
    col = PROB_COL[model]
    w, p = _where(types, step_range, min_amount, only_new)
    return q(f"""
        SELECT step,
               COUNT(*) FILTER (WHERE {col} >= :t) AS alert,
               COUNT(*) FILTER (WHERE {col} >= :t AND is_fraud = 1) AS alert_benar,
               SUM(is_fraud) AS fraud
        FROM trx_scored WHERE {w}
        GROUP BY step ORDER BY step
    """, t=float(thr), **p)
