"""Pilihan palet warna dashboard. Mau menambah palet? Cukup tambah satu entri di PALETTES.

Tiap palet punya versi gelap dan terang, masing-masing 6 warna:
  warna 1    = warna utama (menu aktif, volume transaksi, model GBT)
  warna 2-5  = pembeda kategori (model lain, jenis transaksi, ikon kartu)
  warna 6    = khusus fraud / risiko tinggi

Warna bawaan sudah dicek: kontras >= 3:1 terhadap latar kartu, dan warna yang bersebelahan
di grafik tetap bisa dibedakan pada buta warna merah-hijau (protan/deutan).
"""

PALETTES = {
    "Hijau Neon": {
        "gelap":  ["#a2de32", "#48a4e1", "#d6a008", "#a887f8", "#23baa0", "#f75857"],
        "terang": ["#00a000", "#087bc0", "#d67c68", "#7c57d6", "#00948d", "#be243e"],
    },
    "Pelangi": {
        "gelap":  ["#589dec", "#ed8418", "#56aa77", "#db52b0", "#deb91f", "#f56361"],
        "terang": ["#2671d8", "#d76109", "#35965b", "#c63e9b", "#b09031", "#cf1635"],
    },
    "Permen": {
        "gelap":  ["#0ba690", "#f97fc8", "#e7be45", "#9771ea", "#55aef9", "#fa5b60"],
        "terang": ["#0a9b9d", "#d93f67", "#be8a0b", "#774dce", "#008bf7", "#c93e2d"],
    },
    "Senja": {
        "gelap":  ["#9677e4", "#f69347", "#e45e9f", "#e1b340", "#71b5f8", "#fe526a"],
        "terang": ["#6b3bcd", "#e07838", "#cc3987", "#b98d2f", "#2e81d9", "#ce3b4d"],
    },
    "Laut": {
        "gelap":  ["#5bbde1", "#8085f0", "#25a97b", "#eeb431", "#3d7ce6", "#f27553"],
        "terang": ["#199cd3", "#5662e0", "#278864", "#bc850e", "#0952cb", "#d04b27"],
    },
    "Retro": {
        "gelap":  ["#27a193", "#e0a44a", "#758bdc", "#c96d9f", "#9eb63e", "#f1663d"],
        "terang": ["#0f7d5d", "#bb7e0e", "#4065c1", "#a54275", "#819812", "#d04100"],
    },
    "Ramah Buta Warna": {
        "gelap":  ["#35a1e7", "#e2a52c", "#3d9a76", "#ce85b0", "#b4aa31", "#eb6a3d"],
        "terang": ["#1f73b0", "#cd8410", "#399773", "#d469bd", "#8f8512", "#bd5321"],
    },
}
CUSTOM = "Kustom"
CUSTOM_LABELS = [("Utama", "Main"), *((f"Warna {i}", f"Color {i}") for i in range(2, 6)), ("Fraud", "Fraud")]  # (Indonesia, Inggris)
CUSTOM_DEFAULT = ["#ff8a3d", "#2ec4b6", "#8f7cf7", "#f4c430", "#4ea8f5", "#ff4d6d"]

DEFAULT_MODE = "gelap"
STYLES = ["Solid", "Kaca"]   # Kaca = kartu transparan dengan blur (glass.css)
DEFAULT_STYLE = "Solid"
DEFAULT_PALETTE = "Hijau Neon"

# Warna netral per mode: latar, kartu, garis, dan teks
MODES = {
    "gelap": dict(bg="#0a1013", side="#0d1417", card="#11181b", card2="#182125", line="#223036",
                  ink="#eef3f2", ink2="#a3b1b4", grid="#1f2b30", axis="#34454c",
                  normal="#5d6f77", normal2="#84969d"),
    "terang": dict(bg="#f2f5f4", side="#ffffff", card="#ffffff", card2="#f4f7f6", line="#dde4e2",
                   ink="#141c1f", ink2="#55646a", grid="#e8edec", axis="#bcc8c8",
                   normal="#b3bfc3", normal2="#7b8a90"),
}
