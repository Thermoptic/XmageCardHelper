"""Theme colours ("Solar Mono"). Module-level names are rebound by apply(); read them as colors.X at call time."""
from __future__ import annotations

MODES = ("light", "dark")

# name: (light accent, text on it, dark accent, text on it)
ACCENTS = {
    "Purple":   ("#4B2A8F", "#FFFFFF", "#9B7BF0", "#1A1030"),
    "Orange":   ("#E8590C", "#FFFFFF", "#FF8A4C", "#1C1B18"),
    "Cobalt":   ("#2F54EB", "#FFFFFF", "#7C98FF", "#10163A"),
    "Forest":   ("#2E7D4F", "#FFFFFF", "#5CC48A", "#0E2417"),
    "Plum":     ("#8E24AA", "#FFFFFF", "#C77DDB", "#2A0E33"),
    "Mustard":  ("#D4A017", "#1F1700", "#F2C94C", "#2B2000"),
    "Red":      ("#D32F2F", "#FFFFFF", "#FF7B7B", "#330A0A"),
    "Teal":     ("#00838F", "#FFFFFF", "#4DC7D3", "#06272B"),
    "Graphite": ("#2B2A26", "#FFFFFF", "#EDE8DA", "#1C1B18"),
}
DEFAULT_ACCENT = "Purple"

_PALETTES = {
    "light": dict(BG="#F4F5F8", SIDE="#FFFFFF", PANEL="#FFFFFF", PANEL2="#F4F5F8", BORDER="#DCDEE4", BORDER2="#B9BCC6",
                  TEXT="#1B1B1F", MUTED="#6F7380", OK="#3F7F35", WARN="#C2570C", BAD="#C62828"),
    "dark": dict(BG="#1A1A1D", SIDE="#131315", PANEL="#252528", PANEL2="#1A1A1D", BORDER="#3A3A40", BORDER2="#4A4A52",
                 TEXT="#ECECF0", MUTED="#9B9BA5", OK="#7BC47F", WARN="#F58A3C", BAD="#FF7B7B"),
}

MODE = "light"
ACCENT_NAME = DEFAULT_ACCENT
HD = SEL = BG = SIDE = PANEL = PANEL2 = BORDER = BORDER2 = TEXT = MUTED = SEL = OK = WARN = BAD = ""
ACCENT = ON_ACCENT = ACCENT_TEXT = ""
HD = SEL = ""


def swatch(name: str, mode: str) -> tuple[str, str]:
    lc, lo, dc, do = ACCENTS.get(name, ACCENTS[DEFAULT_ACCENT])
    return (dc, do) if mode == "dark" else (lc, lo)


def blend(a: str, b: str, t: float) -> str:
    """Mix colour a towards b by t (0..1)."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb))


def apply(mode: str, accent: str) -> None:
    global MODE, ACCENT_NAME, ACCENT, ON_ACCENT, ACCENT_TEXT
    mode = mode if mode in MODES else "light"
    accent = accent if accent in ACCENTS else DEFAULT_ACCENT
    MODE, ACCENT_NAME = mode, accent
    g = globals()
    g.update(_PALETTES[mode])
    ACCENT, ON_ACCENT = swatch(accent, mode)
    ACCENT_TEXT = ACCENT
    # tint the neutral surfaces with the accent, so the background follows the accent colour too
    amount = {"BG": 0.05, "SIDE": 0.04, "PANEL2": 0.05, "BORDER": 0.08, "BORDER2": 0.08, "MUTED": 0.10}
    if mode == "dark":
        amount.update(PANEL=0.07, BG=0.07, SIDE=0.06, PANEL2=0.07, BORDER=0.12, BORDER2=0.12)
    else:
        amount.update(PANEL=0.0)
    for k, t in amount.items():
        if t:
            g[k] = blend(g[k], ACCENT, t)
    if mode == "light":
        g["HD"] = blend(ACCENT, "#16131F", 0.68)
        g["SEL"] = blend(ACCENT, "#FFFFFF", 0.89)
    else:
        g["HD"] = blend(ACCENT, "#0E0C14", 0.84)
        g["SEL"] = blend(ACCENT, "#1B1925", 0.78)
    if mode == "light" and accent == "Mustard":
        ACCENT_TEXT = "#9A7300"


apply("light", DEFAULT_ACCENT)
