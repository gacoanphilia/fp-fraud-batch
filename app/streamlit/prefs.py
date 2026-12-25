"""Mengingat pilihan pengguna: bahasa, tampilan, dan filter.

Setiap pilihan langsung berlaku. Bahasa dan tampilan disimpan di alamat (URL) dan cookie browser, jadi tetap sama
saat dashboard dibuka lagi. Filter disimpan di URL, jadi bertahan saat halaman di-refresh.
"""
import re
from urllib.parse import parse_qsl, urlencode

import streamlit as st

from palettes import CUSTOM, CUSTOM_DEFAULT, DEFAULT_MODE, DEFAULT_PALETTE, DEFAULT_STYLE, MODES, PALETTES, STYLES

LANGS = {"id": "Indonesia", "en": "English"}
DEFAULT_LANG = "id"
OPTIONS = {"bahasa": (list(LANGS), DEFAULT_LANG), "mode": (list(MODES), DEFAULT_MODE), "gaya": (STYLES, DEFAULT_STYLE),
           "palet": ([*PALETTES, CUSTOM], DEFAULT_PALETTE)}
COLOR_KEYS = [f"kustom_{i}" for i in range(6)]
COOKIE = "tampilan_dashboard"
SORTS = ["skor", "nominal", "step"]  # urutan daftar di halaman Transaksi Terindikasi


# --- Bahasa dan tampilan -----------------------------------------------------
def get(key: str) -> str:
    return st.session_state.get(key, OPTIONS[key][1])


def colors() -> list[str]:
    return [st.session_state.get(k, c) for k, c in zip(COLOR_KEYS, CUSTOM_DEFAULT)]


def as_params() -> dict:
    out = {k: get(k) for k in OPTIONS}
    if out["palet"] == CUSTOM:
        out["warna"] = "-".join(c.lstrip("#").lower() for c in colors())
    return out


def load():
    """Dipanggil sekali saat dashboard dibuka: URL dulu, lalu cookie, lalu nilai bawaan."""
    ss = st.session_state
    cookie = dict(parse_qsl(st.context.cookies.get(COOKIE, "")))
    # Nilai dari luar hanya diterima kalau ada di daftar pilihan
    for k, (opts, default) in OPTIONS.items():
        ss[k] = next((s[k] for s in (st.query_params, cookie) if s.get(k) in opts), default)
    for k, c in zip(COLOR_KEYS, CUSTOM_DEFAULT):
        ss[k] = c
    for s in (cookie, st.query_params):
        c = s.get("warna", "").lower().split("-")
        if len(c) == 6 and all(re.fullmatch(r"[0-9a-f]{6}", x) for x in c):
            for k, x in zip(COLOR_KEYS, c):
                ss[k] = "#" + x
    ss.cookie_terakhir = as_params()


def keep():
    """Panggil di awal tiap run, sebelum widget dibuat. Streamlit membuang nilai widget yang sedang tidak tampil atau
    yang labelnya berubah (mis. saat ganti bahasa); menulis ulang nilainya membuat semua pilihan bertahan."""
    ss = st.session_state
    for k in list(ss.keys()):
        if k in OPTIONS or str(k).startswith(("f_", "kustom_")):
            ss[k] = ss[k]


def write_cookie():
    """Tulis cookie (berlaku setahun) hanya saat pilihan tampilan berubah."""
    now = as_params()
    if now != st.session_state.cookie_terakhir:
        st.session_state.cookie_terakhir = now
        st.html(f'<script>document.cookie = "{COOKIE}={urlencode(now)}; path=/; max-age=31536000; SameSite=Lax";</script>',
                unsafe_allow_javascript=True)


# --- Filter ------------------------------------------------------------------
def slider_default(threshold: float) -> float:
    """Threshold bawaan model, dibulatkan ke langkah slider (0,001)."""
    return min(max(round(float(threshold), 3), 0.001), 0.999)


def load_filters(short: dict, thresholds: dict, best: str, types: list, lo: int, hi: int):
    """Isi filter dari URL (sekali), lalu pastikan semuanya masih cocok dengan data di database.
    short: nama model -> singkatan; thresholds: nama model -> threshold bawaan."""
    ss, qp = st.session_state, st.query_params
    if "f_model" not in ss:
        by_short = {short[m]: m for m in thresholds}
        ss.f_model = by_short.get(qp.get("f_model"), best)
        for s, m in by_short.items():
            if re.fullmatch(r"0\.\d{1,3}", qp.get(f"f_thr_{s}", "")):
                ss[f"f_thr_{m}"] = slider_default(float(qp[f"f_thr_{s}"]))
        ss.f_types = qp.get("f_types", "").split(",")
        a = re.fullmatch(r"(\d{1,6})-(\d{1,6})", qp.get("f_steps", ""))
        ss.f_steps = (int(a[1]), int(a[2])) if a else (lo, hi)
        ss.f_min = int(qp["f_min"]) if re.fullmatch(r"\d{1,12}", qp.get("f_min", "")) else 0
        ss.f_sedang, ss.f_baru = qp.get("f_sedang") == "1", qp.get("f_baru") == "1"
        ss.f_urut = qp.get("f_urut") if qp.get("f_urut") in SORTS else SORTS[0]
        ss.f_cari = qp.get("f_cari", "")[:20]
        ss.f_types = [t for t in ss.f_types if t in types] or types
    if ss.f_model not in thresholds:
        ss.f_model = best
    for m, t in thresholds.items():
        ss.setdefault(f"f_thr_{m}", slider_default(t))
    a, b = ss.f_steps
    if not lo <= a <= b <= hi:
        ss.f_steps = (lo, hi)


def filter_params(short: dict, thresholds: dict, best: str, types: list, lo: int, hi: int) -> dict:
    """Filter yang berbeda dari bawaan, untuk ditulis ke URL."""
    ss = st.session_state
    out = {f"f_thr_{short[m]}": f"{ss[f'f_thr_{m}']:.3f}" for m, t in thresholds.items()
           if ss[f"f_thr_{m}"] != slider_default(t)}
    checks = {
        "f_model": (short[ss.f_model], ss.f_model != best),
        "f_types": (",".join(ss.f_types), bool(ss.f_types) and set(ss.f_types) != set(types)),
        "f_steps": (f"{ss.f_steps[0]}-{ss.f_steps[1]}", tuple(ss.f_steps) != (lo, hi)),
        "f_min": (str(int(ss.f_min)), ss.f_min > 0),
        "f_sedang": ("1", ss.f_sedang), "f_baru": ("1", ss.f_baru),
        "f_urut": (ss.f_urut, ss.f_urut != SORTS[0]), "f_cari": (ss.f_cari, bool(ss.f_cari)),
    }
    return out | {k: v for k, (v, differs) in checks.items() if differs}
