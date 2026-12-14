# =================================================================
# Maakt docs/aansluitschema.svg (en via Edge/Chrome ook de .png).
#
# Starten:  python docs/maak_aansluitschema.py
#
# Pas je een pin aan in master.ino of slave.ino? Verander dan ook de
# lijsten MASTER_KNOPPEN / SLAVE_KNOPPEN hieronder en draai dit opnieuw.
# =================================================================

import os
import shutil
import subprocess

HIER = os.path.dirname(os.path.abspath(__file__))
SVG_PAD = os.path.join(HIER, "aansluitschema.svg")
PNG_PAD = os.path.join(HIER, "aansluitschema.png")

W, H = 1580, 1330
FONT = "Segoe UI, Arial, sans-serif"

# Pinnen van een Arduino Nano (33 BLE), bovenaanzicht, USB-poort boven.
# RECHTS = de rij met D2..D12, LINKS = de rij met de analoge pinnen.
RIJ_DIGITAAL = ["D12", "D11", "D10", "D9", "D8", "D7", "D6", "D5", "D4", "D3", "D2", "GND", "RST", "RX0", "TX1"]
RIJ_ANALOOG = ["D13", "3V3", "AREF", "A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "+5V", "RST", "GND", "VIN"]

# pin -> (naam op de pill, tekst op de knop, kleur van de draad)
MASTER_KNOPPEN = {
    "D9": ("X", "X", "#e11d48"),
    "D8": ("Y", "Y", "#f97316"),
    "D7": ("A", "A", "#d4a106"),
    "D6": ("B", "B", "#16a34a"),
    "D5": ("RECHTS", "\u25B6", "#0d9488"),
    "D4": ("OMHOOG", "\u25B2", "#2563eb"),
    "D3": ("LINKS", "\u25C0", "#6366f1"),
    "D2": ("OMLAAG", "\u25BC", "#9333ea"),
}
SLAVE_KNOPPEN = {
    "D3": ("SELECT", "SELECT", "#db2777"),
    "D2": ("START", "START", "#dc2626"),
}

PITCH = 46        # afstand tussen pinnen in de tekening
PY0 = 250         # y van de bovenste pin
GND_KLEUR = "#111827"
BORD = "#1d6f8a"
BORD_RAND = "#0f4c5f"

out = []


def add(s):
    out.append(s)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tekst(x, y, t, size=13, kleur="#1e1e2e", anker="start", gewicht="400", extra=""):
    add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{kleur}" text-anchor="{anker}" '
        f'font-weight="{gewicht}" {extra}>{esc(t)}</text>')


def pin_y(i):
    return PY0 + i * PITCH


def pill(cx, cy, t, kleur, breed=150):
    add(f'<rect x="{cx - breed / 2}" y="{cy - 12}" width="{breed}" height="24" rx="12" fill="{kleur}" '
        f'stroke="#ffffff" stroke-width="2"/>')
    tekst(cx, cy + 5, t, 13, "#ffffff", "middle", "700")


def nano(bx, titel, gebruikt):
    """Tekent een Nano 33 BLE (bovenaanzicht, USB boven). gebruikt = {pin: kleur}."""
    bw, by, bh = 210, 190, 740
    lx, rx = bx + 30, bx + 180
    cx = bx + bw / 2
    add(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="12" fill="{BORD}" '
        f'stroke="{BORD_RAND}" stroke-width="3"/>')
    # USB-poort
    add(f'<rect x="{cx - 26}" y="{by - 26}" width="52" height="34" rx="4" fill="#c7cad4" '
        f'stroke="#6c6f85" stroke-width="2"/>')
    tekst(cx + 32, by - 5, "USB-poort", 11, "#4c4f69", "start", "700")
    tekst(cx, by + 30, titel, 20, "#ffffff", "middle", "800")
    tekst(cx, by + 48, "Arduino Nano 33 BLE", 11, "#d9f2fa", "middle")
    # chip
    add(f'<rect x="{cx - 28}" y="{by + 330}" width="56" height="70" rx="5" fill="#232634"/>')
    tekst(cx, by + 369, "nRF52840", 9, "#9ca0b0", "middle")

    for i, (pl, pr) in enumerate(zip(RIJ_ANALOOG, RIJ_DIGITAAL)):
        y = pin_y(i)
        # linker rij: niet gebruikt
        add(f'<rect x="{lx - 7}" y="{y - 7}" width="14" height="14" rx="2" fill="#8fa9b3" stroke="#5f7f8a"/>')
        add(f'<circle cx="{lx}" cy="{y}" r="3" fill="#3b4a50"/>')
        tekst(lx + 14, y + 4, pl, 11, "#9cc9d6", "start")
        # rechter rij
        if pr in gebruikt:
            k = gebruikt[pr]
            add(f'<rect x="{rx - 10}" y="{y - 10}" width="20" height="20" rx="3" fill="#f2c94c" '
                f'stroke="{k}" stroke-width="3"/>')
            add(f'<circle cx="{rx}" cy="{y}" r="4" fill="#3b2f00"/>')
            tekst(rx - 16, y + 5, pr, 15, "#ffffff", "end", "800")
        else:
            add(f'<rect x="{rx - 7}" y="{y - 7}" width="14" height="14" rx="2" fill="#8fa9b3" stroke="#5f7f8a"/>')
            add(f'<circle cx="{rx}" cy="{y}" r="3" fill="#3b4a50"/>')
            tekst(rx - 14, y + 4, pr, 11, "#9cc9d6", "end")
    return rx


def knop(x, y, cap, kleur, cap_breed=None):
    """Knop met 2 aansluitingen. x = linker aansluiting. Geeft x van de rechter aansluiting."""
    body_w = 80 if cap_breed is None else cap_breed + 30
    add(f'<line x1="{x}" y1="{y}" x2="{x + 14}" y2="{y}" stroke="#6b7280" stroke-width="3"/>')
    add(f'<rect x="{x + 14}" y="{y - 18}" width="{body_w}" height="36" rx="8" fill="#374151" '
        f'stroke="#111827" stroke-width="2"/>')
    mid = x + 14 + body_w / 2
    if cap_breed is None:
        add(f'<circle cx="{mid}" cy="{y}" r="15" fill="{kleur}" stroke="#ffffff" stroke-width="2"/>')
        tekst(mid, y + 5, cap, 14, "#ffffff", "middle", "800")
    else:
        add(f'<rect x="{mid - cap_breed / 2}" y="{y - 12}" width="{cap_breed}" height="24" rx="12" '
            f'fill="{kleur}" stroke="#ffffff" stroke-width="2"/>')
        tekst(mid, y + 4, cap, 11, "#ffffff", "middle", "800")
    xr = x + 14 + body_w + 14
    add(f'<line x1="{xr - 14}" y1="{y}" x2="{xr}" y2="{y}" stroke="#6b7280" stroke-width="3"/>')
    for xx in (x, xr):
        add(f'<circle cx="{xx}" cy="{y}" r="5" fill="#ffffff" stroke="#111827" stroke-width="2"/>')
    return xr


def bedrading(pin_x, knoppen, knop_x, pill_x, rail_x, cap_breed=None):
    """Gekleurde draad pin -> knop, zwarte draad knop -> GND-lijn -> GND-pin."""
    ys = []
    for pin, (naam, cap, kleur) in knoppen.items():
        y = pin_y(RIJ_DIGITAAL.index(pin))
        ys.append(y)
        add(f'<line x1="{pin_x + 10}" y1="{y}" x2="{knop_x}" y2="{y}" stroke="{kleur}" '
            f'stroke-width="5" stroke-linecap="round"/>')
        pill(pill_x, y, f"{pin} \u2192 {naam}", kleur)
        xr = knop(knop_x, y, cap, kleur, cap_breed)
        add(f'<line x1="{xr}" y1="{y}" x2="{rail_x}" y2="{y}" stroke="{GND_KLEUR}" stroke-width="4"/>')
        add(f'<circle cx="{rail_x}" cy="{y}" r="5" fill="{GND_KLEUR}"/>')
    gy = pin_y(RIJ_DIGITAAL.index("GND"))
    add(f'<line x1="{rail_x}" y1="{min(ys) - 14}" x2="{rail_x}" y2="{gy}" stroke="{GND_KLEUR}" '
        f'stroke-width="6" stroke-linecap="round"/>')
    add(f'<line x1="{pin_x + 10}" y1="{gy}" x2="{rail_x}" y2="{gy}" stroke="{GND_KLEUR}" '
        f'stroke-width="5" stroke-linecap="round"/>')
    add(f'<circle cx="{rail_x}" cy="{gy}" r="6" fill="{GND_KLEUR}"/>')
    pill(pill_x, gy, "GND \u2192 GND-lijn", GND_KLEUR)
    return min(ys), gy


def kaart(x, y, w, h, titel, regels, kleur="#1e66f5", achter="#eef4ff", size=13, lijn=20):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{achter}" stroke="{kleur}" stroke-width="2"/>')
    tekst(x + 16, y + 28, titel, 15, kleur, "start", "800")
    for i, r in enumerate(regels):
        gewicht = "700" if r.startswith("!") else "400"
        tekst(x + 16, y + 54 + i * lijn, r.lstrip("!"), size, "#1e1e2e", "start", gewicht)


# =================================================================
# TEKENING
# =================================================================
add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
add('<defs><marker id="pijl" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
    'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#1e66f5"/></marker></defs>')
add(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')

tekst(20, 42, "Mega Controller \u2013 aansluitschema", 28, "#1e1e2e", "start", "800")
tekst(20, 68, "Elke knop krijgt 2 draden: een gekleurde naar zijn pin en een zwarte naar GND. "
              "Geen weerstanden nodig.", 15, "#5c5f77")

# ---- PC + USB-kabel ----
add('<rect x="20" y="92" width="180" height="62" rx="10" fill="#303446" stroke="#5c5f77" stroke-width="2"/>')
tekst(110, 119, "PC", 18, "#a6e3a1", "middle", "800")
tekst(110, 140, "spel / controller tester", 11, "#cdd6f4", "middle")
add('<path d="M345,164 C345,118 270,123 200,123" fill="none" stroke="#4c4f69" stroke-width="6" stroke-linecap="round"/>')
tekst(272, 104, "USB-kabel", 12, "#4c4f69", "middle", "700")

# ---- Bluetooth ----
add('<path d="M1058,250 C900,105 610,105 454,250" fill="none" stroke="#1e66f5" stroke-width="3" '
    'stroke-dasharray="10 7" marker-end="url(#pijl)"/>')
add('<rect x="595" y="84" width="320" height="44" rx="10" fill="#e6efff" stroke="#1e66f5" stroke-width="2"/>')
tekst(755, 103, "Bluetooth (draadloos)", 15, "#1e66f5", "middle", "800")
tekst(755, 121, "geen draad tussen Slave en Master!", 12, "#1e66f5", "middle")

# ---- Voeding Slave ----
add('<rect x="1060" y="84" width="210" height="52" rx="10" fill="#fff4e0" stroke="#df8e1d" stroke-width="2"/>')
tekst(1165, 106, "Powerbank / USB-lader", 14, "#8a5a00", "middle", "800")
tekst(1165, 125, "alleen stroom", 12, "#8a5a00", "middle")
add('<line x1="1165" y1="136" x2="1165" y2="164" stroke="#4c4f69" stroke-width="6" stroke-linecap="round"/>')

# ---- Master ----
gebruikt_m = {p: v[2] for p, v in MASTER_KNOPPEN.items()}
gebruikt_m["GND"] = GND_KLEUR
pin_x = nano(240, "MASTER", gebruikt_m)
top, gy = bedrading(pin_x, MASTER_KNOPPEN, 680, 555, 900)
tekst(900, top - 22, "GND-lijn", 13, GND_KLEUR, "middle", "800")
tekst(918, (top + gy) / 2, "alle zwarte draden komen hier samen", 12, "#4c4f69", "middle", "400",
      f'transform="rotate(90 918 {(top + gy) / 2})"')
tekst(345, 958, "Bovenkant van de Nano, USB-poort boven.", 12, "#4c4f69", "middle")
tekst(345, 975, "Zoek de rij met D2 \u2026 D12 (staat op de print).", 12, "#4c4f69", "middle")

# ---- Slave ----
gebruikt_s = {p: v[2] for p, v in SLAVE_KNOPPEN.items()}
gebruikt_s["GND"] = GND_KLEUR
pin_x = nano(1060, "SLAVE", gebruikt_s)
top, gy = bedrading(pin_x, SLAVE_KNOPPEN, 1420, 1330, 1555, cap_breed=60)
tekst(1570, top - 22, "GND-lijn", 13, GND_KLEUR, "end", "800")
tekst(1165, 958, "Bovenkant van de Nano, USB-poort boven.", 12, "#4c4f69", "middle")
tekst(1165, 975, "Zoek de rij met D2 \u2026 D12 (staat op de print).", 12, "#4c4f69", "middle")

kaart(1295, 250, 270, 170, "De Slave", [
    "Heeft maar 2 knoppen:",
    "!START (D2) en SELECT (D3).",
    "Hij praat draadloos met de",
    "Master. Alleen stroom nodig",
    "(powerbank of USB-lader).",
], kleur="#8a5a00", achter="#fff8ec")

# ---- Legenda links ----
add('<rect x="16" y="430" width="212" height="196" rx="12" fill="#f4f5f8" stroke="#9ca0b0" stroke-width="2"/>')
tekst(30, 456, "Legenda", 15, "#1e1e2e", "start", "800")
add('<rect x="30" y="472" width="20" height="20" rx="3" fill="#f2c94c" stroke="#e11d48" stroke-width="3"/>')
tekst(60, 487, "pin die je gebruikt", 12)
add('<rect x="33" y="507" width="14" height="14" rx="2" fill="#8fa9b3" stroke="#5f7f8a"/>')
tekst(60, 519, "pin: niets aansluiten", 12)
add('<line x1="28" y1="546" x2="52" y2="546" stroke="#2563eb" stroke-width="5" stroke-linecap="round"/>')
tekst(60, 550, "draad naar de pin", 12)
add(f'<line x1="28" y1="576" x2="52" y2="576" stroke="{GND_KLEUR}" stroke-width="5" stroke-linecap="round"/>')
tekst(60, 580, "draad naar GND", 12)
add('<circle cx="40" cy="606" r="5" fill="#ffffff" stroke="#111827" stroke-width="2"/>')
tekst(60, 610, "aansluiting van de knop", 12)

# ---- Onderste panelen ----
PY = 1000
# 1. Arcadeknop met microswitch
add(f'<rect x="20" y="{PY}" width="500" height="310" rx="12" fill="#f4f5f8" stroke="#9ca0b0" stroke-width="2"/>')
tekst(36, PY + 30, "Arcadeknop (schakelaar met 3 lipjes)", 16, "#1e1e2e", "start", "800")
sx, sy = 60, PY + 70
add(f'<rect x="{sx}" y="{sy}" width="210" height="70" rx="8" fill="#1f2937"/>')
add(f'<rect x="{sx + 90}" y="{sy - 18}" width="30" height="18" rx="4" fill="#6b7280"/>')
tekst(sx + 105, sy + 42, "microswitch", 12, "#d1d5db", "middle")
#           naam, x,        kleur,      uitleg,             lengte draad
lipjes = [("COM", sx + 35, GND_KLEUR, "zwart \u2192 GND", 60),
          ("NO", sx + 105, "#2563eb", "kleur \u2192 pin", 95),
          ("NC", sx + 175, "#9ca3af", "niet gebruiken", 0)]
for naam, lx_, kl, uitleg, lengte in lipjes:
    add(f'<rect x="{lx_ - 9}" y="{sy + 70}" width="18" height="26" fill="#d1d5db" stroke="#6b7280"/>')
    tekst(lx_ + 14, sy + 92, naam, 14, "#1e1e2e", "start", "800")
    if lengte:
        add(f'<line x1="{lx_}" y1="{sy + 96}" x2="{lx_}" y2="{sy + 96 + lengte}" stroke="{kl}" '
            f'stroke-width="5" stroke-linecap="round"/>')
        tekst(lx_, sy + 116 + lengte, uitleg, 12, kl, "middle", "700")
    else:
        tekst(lx_, sy + 118, uitleg, 12, "#dc2626", "middle", "700")
add(f'<line x1="{sx + 163}" y1="{sy + 72}" x2="{sx + 187}" y2="{sy + 96}" stroke="#dc2626" stroke-width="3"/>')
add(f'<line x1="{sx + 187}" y1="{sy + 72}" x2="{sx + 163}" y2="{sy + 96}" stroke="#dc2626" stroke-width="3"/>')
for i, r in enumerate(["Gebruik COM en NO.",
                       "NO = \u201cnormaal open\u201d.",
                       "Op NC werkt de knop",
                       "omgekeerd: los = ingedrukt!",
                       "",
                       "Welk lipje COM is, staat",
                       "meestal klein op de schakelaar."]):
    tekst(300, PY + 80 + i * 22, r, 13, "#1e1e2e", "start", "700" if i < 2 else "400")

# 2. Kleine drukknop met 4 pootjes
X2 = 540
add(f'<rect x="{X2}" y="{PY}" width="500" height="310" rx="12" fill="#f4f5f8" stroke="#9ca0b0" stroke-width="2"/>')
tekst(X2 + 16, PY + 30, "Kleine drukknop (4 pootjes)", 16, "#1e1e2e", "start", "800")
kx, ky = X2 + 130, PY + 150
add(f'<rect x="{kx - 50}" y="{ky - 50}" width="100" height="100" rx="8" fill="#1f2937"/>')
add(f'<circle cx="{kx}" cy="{ky}" r="28" fill="#4b5563" stroke="#9ca3af" stroke-width="2"/>')
# Binnenin verbonden paren (stippellijn)
add(f'<line x1="{kx - 50}" y1="{ky - 40}" x2="{kx + 50}" y2="{ky - 40}" stroke="#9ca3af" stroke-width="2" stroke-dasharray="4 4"/>')
add(f'<line x1="{kx - 50}" y1="{ky + 40}" x2="{kx + 50}" y2="{ky + 40}" stroke="#9ca3af" stroke-width="2" stroke-dasharray="4 4"/>')
poten = [(kx - 50, ky - 40, -1, "#2563eb"), (kx + 50, ky - 40, 1, "#9ca3af"),
         (kx - 50, ky + 40, -1, "#9ca3af"), (kx + 50, ky + 40, 1, GND_KLEUR)]
for px, py_, richting, kl in poten:
    add(f'<line x1="{px}" y1="{py_}" x2="{px + richting * 22}" y2="{py_}" stroke="#9ca3af" stroke-width="5"/>')
add(f'<line x1="{kx - 72}" y1="{ky - 40}" x2="{kx - 72}" y2="{ky - 85}" stroke="#2563eb" stroke-width="5" stroke-linecap="round"/>')
tekst(kx - 72, ky - 92, "kleur \u2192 pin", 12, "#2563eb", "middle", "700")
add(f'<line x1="{kx + 72}" y1="{ky + 40}" x2="{kx + 72}" y2="{ky + 85}" stroke="{GND_KLEUR}" stroke-width="5" stroke-linecap="round"/>')
tekst(kx + 72, ky + 104, "zwart \u2192 GND", 12, GND_KLEUR, "middle", "700")
for i, r in enumerate(["Neem 2 pootjes die SCHUIN",
                       "tegenover elkaar staan.",
                       "Dan zit het altijd goed,",
                       "hoe je de knop ook draait.",
                       "",
                       "(De pootjes naast elkaar zijn",
                       "soms binnenin al verbonden.)"]):
    tekst(X2 + 255, PY + 80 + i * 22, r, 13, "#1e1e2e", "start", "700" if i < 2 else "400")

# 3. Checklist
X3 = 1060
kaart(X3, PY, 500, 310, "Checklist", [
    "1.  Elke knop: gekleurde draad naar zijn pin (zie hierboven).",
    "2.  Andere kant van elke knop: zwarte draad naar de GND-lijn.",
    "3.  GND-lijn naar de GND-pin, die zit direct onder D2.",
    "4.  Geen weerstanden nodig (de Nano doet dat zelf).",
    "5.  Master met een USB-kabel aan de PC.",
    "6.  Slave op een powerbank of USB-lader.",
    "7.  Start de controller tester: elke knop moet groen",
    "     worden als je hem indrukt.",
    "",
    "!Let op: de 5V-pin van de Nano 33 BLE geeft standaard",
    "!geen stroom. Die heb je hier ook niet nodig.",
], kleur="#16a34a", achter="#effaf1", size=13, lijn=22)

add("</svg>")

with open(SVG_PAD, "w", encoding="utf-8") as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
    f.write("\n".join(out))
print("Geschreven:", SVG_PAD)


# ---- PNG maken met Edge of Chrome (headless) ----
def zoek_browser():
    kandidaten = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for k in kandidaten:
        if os.path.exists(k):
            return k
    return shutil.which("msedge") or shutil.which("chrome")


browser = zoek_browser()
if browser:
    subprocess.run([browser, "--headless", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=1", f"--window-size={W},{H}",
                    f"--screenshot={PNG_PAD}", "file:///" + SVG_PAD.replace("\\", "/")],
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    print("Geschreven:", PNG_PAD if os.path.exists(PNG_PAD) else "(PNG mislukt)")
else:
    print("Geen Edge/Chrome gevonden: alleen de SVG is gemaakt.")
