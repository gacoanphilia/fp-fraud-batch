"""Tema dashboard: mode gelap/terang, palet warna, format angka, komponen kartu, dan gaya grafik.

Aturan supaya dashboard konsisten di semua palet:
- Warna ke-6 palet hanya untuk fraud / risiko tinggi. Transaksi normal memakai abu-abu.
- Tiga model selalu memakai slot warna yang sama di semua grafik.
- Format angka mengikuti bahasa: 1.234,5 (Indonesia) atau 1,234.5 (Inggris).
"""
from dataclasses import dataclass
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from i18n import lang
from palettes import (CUSTOM, CUSTOM_DEFAULT, DEFAULT_MODE, DEFAULT_PALETTE, DEFAULT_STYLE, MODES, PALETTES)

MODEL_SHORT = {
    "Logistic Regression": "LR",
    "Random Forest": "RF",
    "Gradient-Boosted Trees": "GBT",
    "Aturan isFlaggedFraud": "isFlaggedFraud",
}
# Kolom skor per model di tabel trx_scored (daftar tetap -> aman dipakai di SQL)
PROB_COL = {
    "Logistic Regression": "prob_lr",
    "Random Forest": "prob_rf",
    "Gradient-Boosted Trees": "prob_gbt",
}
FONT = '"Plus Jakarta Sans", "Segoe UI", system-ui, sans-serif'
PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}


# --- Hitungan warna ----------------------------------------------------------
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgba(h: str, a: float) -> str:
    return "rgba({},{},{},{})".format(*_rgb(h), a)


def mix(a: str, b: str, t: float) -> str:
    """Campuran dua warna: t=0 -> a, t=1 -> b."""
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b)))


def _lum(h):
    c = [v / 255 for v in _rgb(h)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable(c: str, on: str, ink: str, target: float) -> str:
    """Geser warna sedikit demi sedikit ke warna teks sampai cukup kontras dengan latarnya."""
    out = c
    for i in range(1, 21):
        if contrast(out, on) >= target:
            break
        out = mix(c, ink, i / 20)
    return out


# --- Tema aktif --------------------------------------------------------------
@dataclass(frozen=True)
class Theme:
    mode: str
    cats: tuple            # 5 warna kategori; cats[0] = warna utama
    fraud: str
    bg: str
    side: str
    card: str
    card2: str
    line: str
    ink: str
    ink2: str
    grid: str
    axis: str
    normal: str
    normal2: str

    @property
    def accent(self):
        return self.cats[0]

    @property
    def fraud_text(self):  # versi untuk tulisan kecil, kontras minimal 4,5:1
        return readable(self.fraud, self.card, self.ink, 4.5)

    @property
    def models(self):
        return {"Gradient-Boosted Trees": self.cats[0], "Logistic Regression": self.cats[1],
                "Random Forest": self.cats[2], "Aturan isFlaggedFraud": self.normal2}

    @property
    def risk(self):
        return {"Tinggi": self.fraud, "Sedang": mix(self.fraud, self.card, 0.45), "Rendah": self.normal}

    @property
    def heat(self):
        """Skala satu warna: dari hampir menyatu dengan kartu sampai warna fraud penuh."""
        base = mix(self.card, self.fraud, 0.07)
        return [[0, base], [0.5, mix(base, self.fraud, 0.42)], [1, self.fraud]]


def palette_colors(name: str, mode: str) -> list[str]:
    if name == CUSTOM:
        m = MODES[mode]
        raw = [st.session_state.get(f"kustom_{i}", c) for i, c in enumerate(CUSTOM_DEFAULT)]
        return [readable(c, m["card"], m["ink"], 3.0) for c in raw]
    return PALETTES[name][mode]


def current() -> Theme:
    """Tema untuk pengunjung ini. Dibaca dari session_state, jadi dua orang bisa memakai tema berbeda."""
    mode = st.session_state.get("mode", DEFAULT_MODE)
    name = st.session_state.get("palet", DEFAULT_PALETTE)
    c = palette_colors(name, mode)
    return Theme(mode=mode, cats=tuple(c[:5]), fraud=c[5], **MODES[mode])


# --- Format angka (mengikuti bahasa) ------------------------------------------
def _swap(s: str) -> str:
    """Python menulis 1,234.5. Untuk Bahasa Indonesia, titik dan koma ditukar."""
    if lang() == "en":
        return s
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def num(x, d: int = 0) -> str:
    """1234567.8 -> '1.234.568' (d=0) atau '1.234.567,8' (d=1)."""
    if x is None:
        return "–"
    return _swap(f"{x:,.{d}f}")


def relocale(s: str) -> str:
    """Angka dari database sudah berupa teks format Indonesia (6.362.620). Ubah pemisahnya untuk Inggris."""
    return s.replace(".", ",") if lang() == "en" else s


def pct(x, d: int = 1) -> str:
    """0.00129 -> '0,129%'. Untuk angka sangat kecil, desimal ditambah otomatis."""
    if x is None:
        return "–"
    v = x * 100
    if 0 < abs(v) < 0.1 and d < 3:
        d = 3
    return _swap(f"{v:.{d}f}") + "%"


def short(x, d: int = 1) -> str:
    """Angka besar diringkas: 1,2 rb / 3,4 jt / 5,6 M / 1,1 T, atau 1.2K / 3.4M / 5.6B / 1.1T."""
    if x is None:
        return "–"
    units = ("T", "B", "M", "K") if lang() == "en" else (" T", " M", " jt", " rb")
    for div, suf in zip((1e12, 1e9, 1e6, 1e3), units):
        if abs(x) >= div:
            return _swap(f"{x / div:.{d}f}") + suf
    return num(x)


def ratio(a, b) -> str:
    """Perbandingan 'a kali b' yang enak dibaca: 12,3x."""
    if not b:
        return "–"
    r = a / b
    return _swap(f"{r:.1f}") + "x" if r < 100 else num(r) + "x"


# --- Komponen HTML -----------------------------------------------------------
def html(s: str):
    """Tulis HTML tanpa spasi di awal baris (supaya Markdown tidak menganggapnya blok kode)."""
    st.markdown("".join(line.strip() + " " for line in s.splitlines() if line.strip()), unsafe_allow_html=True)


def icon(name: str) -> str:
    """Ikon Material Symbols bawaan Streamlit. Daftar nama: fonts.google.com/icons"""
    return f'<span class="ms" aria-hidden="true">{name}</span>'


def card(key: str):
    """Kartu berbingkai. Pakai: with card('nama'): ..."""
    return st.container(key=f"card_{key}", height="stretch")


def head(title: str, note: str = "", tag: str = ""):
    """Judul kartu + penjelasan singkat + penanda cakupan data (mis. 'Seluruh data')."""
    t = f'<span class="tag">{tag}</span>' if tag else ""
    n = f'<p class="cnote">{note}</p>' if note else ""
    html(f'<div class="chead"><div class="ctitle">{title}</div>{t}</div>{n}')


def note(text: str):
    html(f'<p class="note">{text}</p>')


def kpis(items: list[tuple]):
    """Baris kartu angka. Tiap item: (ikon, label, nilai, keterangan[, 'fraud'])."""
    n = len(items)
    cells = ""
    for i, it in enumerate(items):
        cls = "k-fraud" if len(it) > 4 and it[4] == "fraud" else f"k{i % 5}"
        cells += (f'<div class="kpi {cls}"><div class="kico">{icon(it[0])}</div><div class="kbody">'
                  f'<div class="klab">{it[1]}</div><div class="kval">{it[2]}</div>'
                  f'<div class="ksub">{it[3]}</div></div></div>')
    html(f'<div class="kpis n{n}">{cells}</div>')


def table(rows: list[list], headers: list[str], align: str = "", height: int | None = None):
    """Tabel HTML supaya ikut warna tema (st.dataframe digambar di canvas, tidak bisa ikut CSS).
    align: satu huruf per kolom, l = kiri, r = kanan. Isi sel harus sudah aman (pakai esc() untuk teks)."""
    align = align or "l" * len(headers)
    th = "".join(f'<th class="{a}">{h}</th>' for h, a in zip(headers, align))
    tr = "".join("<tr>" + "".join(f'<td class="{a}">{c}</td>' for c, a in zip(r, align)) + "</tr>" for r in rows)
    h = f' style="max-height:{height}px"' if height else ""
    html(f'<div class="twrap"{h}><table class="tbl"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>')


esc = escape


def meter(v: float, text: str, cls: str = "") -> str:
    """Batang kecil di dalam sel tabel, v antara 0 dan 1."""
    w = max(0.0, min(1.0, float(v))) * 100
    return f'<span class="meter {cls}"><i style="width:{w:.1f}%"></i></span><span class="mtx">{text}</span>'


def pill(text: str, cls: str = "") -> str:
    return f'<span class="pill {cls}">{text}</span>'


# --- Gaya grafik -------------------------------------------------------------
def style(fig: go.Figure, height: int = 300, legend: bool = True) -> go.Figure:
    """Gaya dasar: latar transparan (mengikuti kartu), grid tipis, warna teks dari tema."""
    T = current()
    fig.update_layout(
        template="plotly_dark" if T.mode == "gelap" else "plotly_white",
        height=height,
        margin=dict(l=4, r=12, t=30 if legend else 8, b=4),
        font=dict(family=FONT, size=12, color=T.ink),
        separators=".," if lang() == "en" else ",.",
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                    font=dict(size=12, color=T.ink2), title=None, bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor=T.card2, bordercolor=T.axis, font=dict(color=T.ink, size=12, family=FONT)),
        bargap=0.3,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=False, linecolor=T.axis, ticks="", tickfont=dict(color=T.ink2, size=11),
                     title_font=dict(color=T.ink2, size=11), title_standoff=8, zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=T.grid, linecolor="rgba(0,0,0,0)", tickfont=dict(color=T.ink2, size=11),
                     title_font=dict(color=T.ink2, size=11), title_standoff=8, zeroline=False, automargin=True)
    return fig


def show(fig: go.Figure, key: str):
    st.plotly_chart(fig, config=PLOTLY_CONFIG, theme=None, width="stretch", key=f"fig_{key}")


# --- CSS ---------------------------------------------------------------------
def glass_vars(T: Theme) -> dict:
    """Warna untuk gaya Kaca (glass.css). Kepekatan kartu dijaga supaya teks tetap kontras di semua palet."""
    dark = T.mode == "gelap"
    v = {f"g-glow{i}": rgba(T.cats[i], 0.30 if dark else 0.34) for i in (0, 1, 3, 4)}
    v |= {
        "g-card": rgba(T.card, 0.60 if dark else 0.66), "g-bar": rgba(T.card, 0.55 if dark else 0.60),
        "g-head": rgba(T.card, 0.30), "g-fill": "rgba(255,255,255,.07)" if dark else "rgba(255,255,255,.55)",
        "g-line": "rgba(255,255,255,.13)" if dark else "rgba(20,28,31,.10)",
        "g-edge": "rgba(255,255,255,.26)" if dark else "rgba(255,255,255,.95)",
        "g-edge2": "rgba(255,255,255,.06)" if dark else "rgba(255,255,255,.45)",
        "g-sheen": "rgba(255,255,255,.07)" if dark else "rgba(255,255,255,.55)",
        "g-shadow": "rgba(0,0,0,.65)" if dark else "rgba(30,50,55,.28)",
    }
    # Warna tulisan kecil dihitung terhadap bagian kartu yang paling sulit dibaca (tepat di atas cahaya latar)
    spots = [mix(mix(T.bg, T.cats[i], 0.30 if dark else 0.34), T.card, 0.55 if dark else 0.60) for i in (0, 1, 3, 4)]
    if dark:
        spots = [mix(s, "#ffffff", 0.07) for s in spots]
    worst = min(spots, key=lambda s: contrast(T.ink, s))
    v["fraud-text"] = readable(T.fraud, worst, T.ink, 4.5)
    v["accent-text"] = readable(T.accent, worst, T.ink, 4.5)
    return v


def inject_css():
    """Pasang CSS sesuai mode dan palet aktif. Isi gayanya ada di style.css; warna masuk lewat variabel CSS."""
    T = current()
    v = {
        "bg": T.bg, "side": T.side, "card": T.card, "card2": T.card2, "line": T.line, "ink": T.ink, "ink2": T.ink2,
        "axis": T.axis, "normal": T.normal, "fraud": T.fraud, "fraud-text": T.fraud_text,
        "fraud-soft": rgba(T.fraud, 0.16 if T.mode == "gelap" else 0.10),
        "accent": T.accent, "accent-text": readable(T.accent, T.card, T.ink, 4.5),
        "accent-soft": rgba(T.accent, 0.16 if T.mode == "gelap" else 0.12),
        "on-accent": "#0b1114" if contrast("#0b1114", T.accent) >= contrast("#ffffff", T.accent) else "#ffffff",
        "scheme": "dark" if T.mode == "gelap" else "light",
    }
    for i, c in enumerate(T.cats):
        v[f"c{i}"] = c
        v[f"c{i}-soft"] = rgba(c, 0.18 if T.mode == "gelap" else 0.13)
    glass = st.session_state.get("gaya", DEFAULT_STYLE) == "Kaca"
    if glass:
        v |= glass_vars(T)
    root = ":root{" + "".join(f"--{k}:{x};" for k, x in v.items()) + "}"

    # Contoh warna di samping nama palet: potongan warna rata, digambar dari daftar palet
    sw = ""
    for i, name in enumerate([*PALETTES, CUSTOM], start=1):
        c = palette_colors(name, T.mode)
        stops = ",".join(f"{x} {k * 100 / 6:.2f}% {(k + 1) * 100 / 6:.2f}%" for k, x in enumerate(c))
        sw += f'.st-key-palet [role="radiogroup"] label:nth-child({i})::after{{background:linear-gradient(90deg,{stops});}}'
    here = Path(__file__).parent
    css = (here / "style.css").read_text(encoding="utf-8")
    if glass:
        css += (here / "glass.css").read_text(encoding="utf-8")
    st.html(f"<style>{root}{css}{sw}</style>")
