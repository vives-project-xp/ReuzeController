# =================================================================
# MEGA ARCADE - KIDS EDITIE
# Hoofdmenu, Sterrenjacht, Pong, Vier op een Rij en Space Invaders.
# Kleurrijk, met animaties, confetti en geluid. Schaalt mee met het venster.
# Werkt met Arduino (sensoren D2..D9) EN toetsenbord/muis tegelijk.
#
# Installatie:  pip install pyserial   (alleen nodig voor de Arduino)
# =================================================================

import time
import random
import math
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

try:
    import winsound  # geluid (alleen Windows); op andere systemen blijft het stil
except ImportError:
    winsound = None

# ---------------- Instellingen ----------------
SENSOR_NAMES = ["OMLAAG", "LINKS", "OMHOOG", "RECHTS", "BTN_B", "BTN_A", "BTN_Y", "BTN_X"]
W, H = 900, 640          # start-resolutie
HUD_H = 70               # hoogte van de balk bovenaan
BAUD = 115200

# ---------------- Stijl (centraal) ----------------
FONT = "Comic Sans MS"          # speels, kindvriendelijk lettertype
EMOJI = "Segoe UI Emoji"        # voor iconen
DARK = "#2b2d42"
CONFETTI = ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93", "#ff9f1c", "#ff7eb6"]
RAINBOW = ["#ff595e", "#ff9f1c", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93"]

# Per spel: naam, icoon, kleur, achtergrond (boven, onder), korte uitleg
GAMES = {
    0: dict(name="Mega Arcade", icon="🎮", color="#ff7eb6", bg=("#4a1f8c", "#ff7eb6"), desc=""),
    1: dict(name="Sterrenjacht", icon="🌟", color="#ff9f1c", bg=("#1b1464", "#7b4fe0"), desc="Vang alle sterren!"),
    2: dict(name="Pong", icon="🏓", color="#2ec4b6", bg=("#0b6e4f", "#52e3a8"), desc="Sla de bal terug!"),
    3: dict(name="Vier op een Rij", icon="🔴", color="#ef476f", bg=("#1d4ed8", "#7dc4ff"), desc="Maak er vier op een rij!"),
    4: dict(name="Space Invaders", icon="👾", color="#8338ec", bg=("#060b33", "#2f3bb0"), desc="Schiet de aliens!"),
}

SOUNDS = {
    "click": [(520, 40)],
    "pop": [(700, 50)],
    "good": [(660, 70), (880, 110)],
    "bad": [(330, 140)],
    "win": [(523, 90), (659, 90), (784, 90), (1047, 260)],
    "lose": [(392, 150), (330, 150), (262, 250)],
}


class Sound:
    """Eenvoudige geluidseffecten met mute-knop."""
    muted = False

    @classmethod
    def play(cls, kind):
        if cls.muted or winsound is None:
            return
        seq = SOUNDS.get(kind, [])

        def run():
            for f, d in seq:
                try:
                    winsound.Beep(f, d)
                except Exception:
                    break
        threading.Thread(target=run, daemon=True).start()


# ---------------- Kleurhulpjes ----------------
def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp_color(a, b, t):
    t = max(0.0, min(1.0, t))
    ra, ga, ba = hex_rgb(a)
    rb, gb, bb = hex_rgb(b)
    return "#%02x%02x%02x" % (int(ra + (rb - ra) * t), int(ga + (gb - ga) * t), int(ba + (bb - ba) * t))


def lighten(c, t=0.25):
    return lerp_color(c, "#ffffff", t)


def darken(c, t=0.35):
    return lerp_color(c, "#000000", t)


# ---------------- Arduino ----------------
def detect_default_port():
    """Zoek automatisch naar de best passende COM-poort (bijv. Arduino)."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    # Alleen een echte Arduino kiezen. Een willekeurige andere poort (bijv. een
    # Bluetooth-COM-poort van Windows) kan bij het openen seconden blijven hangen.
    for p in list_ports.comports():
        omschrijving = (p.description or "").lower()
        if p.vid == 0x2341 or "arduino" in omschrijving or "nano" in omschrijving:
            return p.device
    return None


class SerialReader:
    """Leest sensorstatus in een achtergrondthread vanaf de Arduino.

    De thread opent de poort zelf (zodat het venster nooit blokkeert) en
    probeert het elke seconde opnieuw als de USB-kabel los gaat.
    """

    def __init__(self, port):
        import serial            # ImportError als pyserial ontbreekt
        self._serial_mod = serial
        self.port = port
        self.state = {n: 0 for n in SENSOR_NAMES}
        self.last_rx = 0.0
        self.connected = False
        self._lock = threading.Lock()
        self._ser = None
        self._stop = False
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()

    def _drop(self):
        """Verbinding kwijt: alles loslaten en de poort sluiten."""
        with self._lock:
            self.connected = False
            for n in self.state:
                self.state[n] = 0
        try:
            if self._ser:
                self._ser.close()
        except Exception:
            pass
        self._ser = None

    def _reader(self):
        while not self._stop:
            # (Opnieuw) verbinden
            if self._ser is None:
                try:
                    ser = self._serial_mod.Serial(self.port, BAUD, timeout=0.5)
                except Exception:
                    time.sleep(1.0)
                    continue
                if self._stop:
                    ser.close()
                    break
                self._ser = ser
                with self._lock:
                    self.connected = True

            try:
                raw = self._ser.readline()
            except Exception:
                self._drop()          # USB-kabel los? -> straks opnieuw proberen
                if not self._stop:
                    time.sleep(1.0)
                continue
            if not raw:
                continue
            try:
                line = raw.decode("utf-8", "replace").strip()
                parts = line.split()
                # 9 delen = losse Nano (8 knoppen), 11 delen = Master + BLE Slave
                # (8 knoppen + Start/Select). We gebruiken de eerste 8.
                if line.startswith("S") and len(parts) in (9, 11):
                    bits = parts[1:9]
                    if all(b in ("0", "1") for b in bits):
                        with self._lock:
                            for name, b in zip(SENSOR_NAMES, bits):
                                self.state[name] = 1 if b == "1" else 0
                            self.last_rx = time.time()
            except Exception:
                pass

    def get_state(self):
        with self._lock:
            # Al een seconde niets gehoord? Dan niets als ingedrukt melden,
            # anders blijft een knop "hangen" als de verbinding wegvalt.
            if time.time() - self.last_rx > 1.0:
                return {n: 0 for n in SENSOR_NAMES}
            return dict(self.state)

    @property
    def alive(self):
        with self._lock:
            return self.connected and (time.time() - self.last_rx) < 1.0

    def close(self):
        self._stop = True
        ser = self._ser
        try:
            if ser:
                ser.close()
        except Exception:
            pass


# ---------------- Hoofdapplicatie ----------------
class App:
    """Beheert welk scherm (menu of spel) actief is."""

    def __init__(self, root):
        self.root = root
        self.root.title("Mega Arcade 🎮")
        self.root.geometry(f"{W}x{H + 45}")
        self.root.minsize(700, 520)
        self.port = None
        self.reader = None
        self.current_screen = None
        self.show_main_menu()       # zoekt zelf de Arduino-poort

    def set_port(self, port, force=False):
        # Zelfde poort? Verbinding gewoon houden (de lezer verbindt zelf
        # opnieuw als de kabel los ging). Alleen met force echt opnieuw openen.
        if self.reader and self.reader.port == port and not force:
            return
        if self.reader:
            self.reader.close()
            self.reader = None
        if port:
            try:
                self.reader = SerialReader(port)
            except Exception:
                self.reader = None

    def show_main_menu(self):
        # Nog geen controller? Misschien is de Arduino intussen ingeplugd.
        if self.reader is None:
            port = detect_default_port()
            if port:
                self.port = port
                self.set_port(port)
        if self.current_screen:
            self.current_screen.destroy()
        self.current_screen = MainMenu(self.root, self)

    def start_game(self, game_type, players, port):
        self.set_port(port)
        if self.current_screen:
            self.current_screen.destroy()
        classes = {1: InputTestGame, 2: PongGame, 3: ConnectFourGame, 4: SpaceInvadersGame}
        self.current_screen = classes[game_type](self.root, self, players)


# ---------------- Basis voor alle schermen ----------------
class BaseGame:
    """Gedeelde basis: achtergrond, knoppen, HUD, confetti en eindscherm."""

    DEMO_KEYS = {
        "Up": "OMHOOG", "w": "OMHOOG", "W": "OMHOOG",
        "Down": "OMLAAG", "s": "OMLAAG", "S": "OMLAAG",
        "Left": "LINKS", "a": "LINKS", "A": "LINKS",
        "Right": "RECHTS", "d": "RECHTS", "D": "RECHTS",
        "1": "BTN_B", "2": "BTN_A", "3": "BTN_Y", "4": "BTN_X",
        "space": "BTN_A", "Return": "BTN_A",
    }

    def __init__(self, root, app, theme=0):
        self.root = root
        self.app = app
        self.reader = app.reader
        self.theme = GAMES[theme]
        self.accent = self.theme["color"]
        self.bg = self.theme["bg"]

        self.demo_keys = set()
        self.last_tick = time.time()
        self.mouse = (-1, -1)
        self.buttons = []          # klikbare knoppen van het huidige beeld
        self.particles = []        # confetti / sterretjes
        self.rain_until = 0.0
        self.ended = False
        self.end_title = ""
        self.end_sub = ""
        self.end_stars = 3
        self._font_cache = {}
        self.stars = [(random.random(), random.random(), random.uniform(1.5, 4), random.uniform(1.5, 3.5))
                      for _ in range(45)]

        self.container = tk.Frame(root, bg=self.bg[0])
        self.container.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.container, bg=self.bg[0], highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        # Onderbalk voor de Arduino-verbinding
        tb_bg = darken(self.bg[0], 0.3)
        self.toolbar = tk.Frame(self.container, bg=tb_bg, height=45)
        self.toolbar.pack(fill="x", side="bottom")
        tk.Label(self.toolbar, text="🔌 Arduino-poort:", bg=tb_bg, fg="white",
                 font=(FONT, 10, "bold")).pack(side="left", padx=(12, 4))
        self.cb_var = tk.StringVar()
        self.port_cb = ttk.Combobox(self.toolbar, textvariable=self.cb_var, width=12, state="readonly")
        self.port_cb.pack(side="left", padx=4, pady=8)
        self.refresh_ports()
        tk.Button(self.toolbar, text="Verbinden", command=self.reconnect, bg="#ffca3a", fg=DARK,
                  font=(FONT, 10, "bold"), relief="flat", padx=10).pack(side="left", padx=6, pady=8)

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<Button-1>", self._on_click)
        root.bind("<KeyPress>", lambda e: self.on_key(e, True))
        root.bind("<KeyRelease>", lambda e: self.on_key(e, False))
        root.bind("<Escape>", lambda e: self.app.show_main_menu())
        root.bind("y", lambda e: self.app.show_main_menu())
        root.bind("Y", lambda e: self.app.show_main_menu())

        # Voorkom dat een nog ingedrukte knop meteen een actie triggert
        self.state = self._current_state()
        self.prev_state = dict(self.state)

    # ----- afmetingen en lettertypes -----
    def get_width(self):
        w = self.canvas.winfo_width()
        return w if w > 100 else W

    def get_height(self):
        h = self.canvas.winfo_height()
        return h if h > 100 else H

    def scale(self):
        return max(0.75, min(1.6, min(self.get_width() / W, self.get_height() / 600)))

    def font(self, size, bold=True, emoji=False):
        return (EMOJI if emoji else FONT, max(7, int(size * self.scale())), "bold" if bold else "normal")

    # ----- invoer -----
    def refresh_ports(self):
        try:
            from serial.tools import list_ports
            ports = [p.device for p in list_ports.comports()]
        except ImportError:
            ports = []
        self.port_cb["values"] = ports
        if ports:
            cur = self.app.port or detect_default_port()
            if cur in ports:
                self.port_cb.set(cur)

    def reconnect(self):
        port = self.cb_var.get()
        if not port:
            return
        self.app.port = port
        self.app.set_port(port, force=True)
        self.reader = self.app.reader

    def on_key(self, event, pressed):
        if pressed:
            self.demo_keys.add(event.keysym)
        else:
            self.demo_keys.discard(event.keysym)

    def _keyboard_state(self):
        s = {n: 0 for n in SENSOR_NAMES}
        for k in self.demo_keys:
            name = self.DEMO_KEYS.get(k)
            if name:
                s[name] = 1
        return s

    def _current_state(self):
        # Hardware en toetsenbord werken tegelijk
        hw = self.reader.get_state() if self.reader is not None else {n: 0 for n in SENSOR_NAMES}
        kb = self._keyboard_state()
        return {n: (hw.get(n, 0) or kb.get(n, 0)) for n in SENSOR_NAMES}

    def pressed(self, name):
        """True op het moment dat een knop net is ingedrukt."""
        return bool(self.state[name] and not self.prev_state[name])

    def save_prev(self):
        self.prev_state = dict(self.state)

    def _screen_alive(self):
        try:
            return self.container.winfo_exists()
        except Exception:
            return False

    # Muis: eerst knoppen controleren, dan het spel zelf
    def _on_motion(self, e):
        self.mouse = (e.x, e.y)
        self.on_motion(e)

    def _on_drag(self, e):
        self.mouse = (e.x, e.y)
        self.on_drag(e)

    def _on_click(self, e):
        self.mouse = (e.x, e.y)
        for x1, y1, x2, y2, cb in reversed(self.buttons):
            if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                Sound.play("click")
                cb()
                return
        self.on_click(e)

    def on_motion(self, e): pass
    def on_drag(self, e): pass
    def on_click(self, e): pass
    def restart(self): pass

    # ----- tekenen: basis -----
    def begin_frame(self, now):
        """Wis het scherm en teken kleurverloop + twinkelende sterretjes."""
        c = self.canvas
        c.delete("all")
        self.buttons = []
        w, h = self.get_width(), self.get_height()
        bands = 24
        for i in range(bands):
            c.create_rectangle(0, h * i / bands, w, h * (i + 1) / bands + 1,
                               fill=lerp_color(self.bg[0], self.bg[1], i / (bands - 1)), outline="")
        for sx, sy, sp, sz in self.stars:
            tw = 0.5 + 0.5 * math.sin(now * sp + sx * 10)
            r = sz * (0.4 + tw)
            x, y = sx * w, sy * h
            c.create_oval(x - r, y - r, x + r, y + r, fill=lighten(self.bg[1], 0.6), outline="")

    def rrect(self, x1, y1, x2, y2, r, **kw):
        """Afgeronde rechthoek."""
        r = max(1, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def draw_button(self, x1, y1, x2, y2, text, color, cb, size=15, fg="#ffffff", emoji=False):
        """Grote afgeronde knop met hover-effect."""
        mx, my = self.mouse
        hov = x1 <= mx <= x2 and y1 <= my <= y2
        g = 4 if hov else 0
        r = (y2 - y1) / 2
        self.rrect(x1 - g + 2, y1 - g + 5, x2 + g + 2, y2 + g + 5, r, fill=darken(color, 0.4), outline="")
        self.rrect(x1 - g, y1 - g, x2 + g, y2 + g, r, fill=lighten(color, 0.18) if hov else color,
                   outline=lighten(color, 0.5), width=2)
        self.canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=text, fill=fg,
                                font=self.font(size, emoji=emoji))
        self.buttons.append((x1, y1, x2, y2, cb))

    def toggle_mute(self):
        Sound.muted = not Sound.muted

    def draw_controls(self, with_menu=True):
        """Menu-knop, mute-knop en Arduino-status rechtsboven."""
        w = self.get_width()
        x = w - 12
        if with_menu:
            self.draw_button(x - 124, 12, x, 56, "🏠 Menu", "#ff9f1c", self.app.show_main_menu, size=14)
            x -= 136
        self.draw_button(x - 56, 12, x, 56, "🔇" if Sound.muted else "🔊", "#3a86ff", self.toggle_mute,
                         size=14, emoji=True)
        x -= 68
        alive = self.reader is not None and self.reader.alive
        self.canvas.create_text(x, 34, text="🎮", anchor="e", font=self.font(16, emoji=True))
        self.canvas.create_oval(x - 40, 28, x - 28, 40, fill="#2bd96b" if alive else "#ffca3a", outline="white")

    def draw_hud(self, title):
        c = self.canvas
        w = self.get_width()
        c.create_rectangle(0, 0, w, HUD_H, fill=darken(self.accent, 0.5), outline="")
        c.create_rectangle(0, HUD_H - 6, w, HUD_H, fill=self.accent, outline="")
        c.create_text(18, HUD_H / 2 - 3, text=title, anchor="w", fill="white", font=self.font(20))
        self.draw_controls()

    def draw_hint(self, text):
        c = self.canvas
        w, h = self.get_width(), self.get_height()
        c.create_text(w / 2, h - 16, text=text, fill="white", font=self.font(11))

    # ----- confetti en deeltjes -----
    def burst(self, x, y, n=30, colors=None):
        colors = colors or CONFETTI
        for _ in range(n):
            a = random.uniform(0, 2 * math.pi)
            sp = random.uniform(120, 420)
            self.particles.append([x, y, math.cos(a) * sp, math.sin(a) * sp - 150, random.choice(colors),
                                   random.uniform(0.8, 1.6), random.uniform(5, 10),
                                   random.choice(("o", "r", "s")), 700])

    def sparkle(self, x, y, color):
        """Klein sterretje achter een bewegend object."""
        self.particles.append([x + random.uniform(-6, 6), y + random.uniform(-6, 6),
                               random.uniform(-30, 30), random.uniform(-30, 30), color,
                               0.5, random.uniform(3, 6), "o", 0])

    def celebrate(self, seconds=3.0):
        self.rain_until = time.time() + seconds
        Sound.play("win")

    def update_particles(self, dt, now):
        if now < self.rain_until:
            w = self.get_width()
            for _ in range(3):
                self.particles.append([random.uniform(0, w), HUD_H, random.uniform(-60, 60),
                                       random.uniform(80, 240), random.choice(CONFETTI),
                                       random.uniform(1.5, 2.5), random.uniform(5, 9),
                                       random.choice(("o", "r", "s")), 120])
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += p[8] * dt
            p[5] -= dt
        self.particles = [p for p in self.particles if p[5] > 0]

    def draw_particles(self):
        c = self.canvas
        for x, y, _, _, col, life, size, shape, _ in self.particles:
            s = size * min(1.0, life)
            if shape == "o":
                c.create_oval(x - s, y - s, x + s, y + s, fill=col, outline="")
            elif shape == "r":
                c.create_rectangle(x - s, y - s / 2, x + s, y + s / 2, fill=col, outline="")
            else:
                c.create_text(x, y, text="★", fill=col, font=(FONT, int(s * 2.2), "bold"))

    # ----- eindscherm -----
    def end_game(self, title, sub, stars=3, win=True):
        self.ended = True
        self.end_title, self.end_sub, self.end_stars = title, sub, stars
        if win:
            self.celebrate()
        else:
            Sound.play("lose")

    def draw_end(self, now):
        """Vrolijk eindscherm met sterren-beloning en knoppen."""
        c = self.canvas
        s = self.scale()
        w, h = self.get_width(), self.get_height()
        pw, ph = min(w - 40, 540 * s), 320 * s
        cx, cy = w / 2, (h + HUD_H) / 2
        x1, y1, x2, y2 = cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2
        self.rrect(x1 + 6, y1 + 10, x2 + 6, y2 + 10, 30, fill=darken(self.bg[0], 0.5))
        self.rrect(x1, y1, x2, y2, 30, fill="#fffdf5", outline=self.accent, width=6)
        bounce = math.sin(now * 4) * 5
        c.create_text(cx, y1 + ph * 0.2 + bounce, text=self.end_title, fill=self.accent,
                      font=self.font(26), width=pw - 30, justify="center")
        stars = "".join("⭐" if i < self.end_stars else "☆" for i in range(3))
        c.create_text(cx, y1 + ph * 0.46, text=stars, font=self.font(30, emoji=True), fill="#ffca3a")
        c.create_text(cx, y1 + ph * 0.64, text=self.end_sub, fill=DARK, font=self.font(14),
                      width=pw - 40, justify="center")
        bw, bh, by = 170 * s, 50 * s, y1 + ph * 0.8
        self.draw_button(cx - bw - 10, by, cx - 10, by + bh, "🔁 Opnieuw", "#2ec4b6", self.restart_game, size=14)
        self.draw_button(cx + 10, by, cx + bw + 10, by + bh, "🏠 Menu", "#ff9f1c", self.app.show_main_menu, size=14)

    def restart_game(self):
        self.ended = False
        self.particles = []
        self.rain_until = 0.0
        self.restart()

    def destroy(self):
        try:
            self.container.destroy()
        except Exception:
            pass


# ---------------- Hoofdmenu ----------------
class MainMenu(BaseGame):
    """Kleurrijk hoofdmenu met 4 grote spelkaarten."""

    def __init__(self, root, app):
        super().__init__(root, app, theme=0)
        self.selected = 0          # 0..3 -> spel 1..4
        self.player_choice = 1
        self.hover = [0.0] * 4     # animatie voor hover/selectie
        self._fm = {}
        self.tick()

    def layout(self):
        w, h = self.get_width(), self.get_height()
        gap = int(18 * self.scale())
        top, bottom = h * 0.40, h - 56
        ch = (bottom - top - gap) / 2
        cw = min((w - 3 * gap) / 2, 470)
        x0 = (w - (2 * cw + gap)) / 2
        rects = []
        for i in range(4):
            col, row = i % 2, i // 2
            x1 = x0 + col * (cw + gap)
            y1 = top + row * (ch + gap)
            rects.append((x1, y1, x1 + cw, y1 + ch))
        return rects

    def on_motion(self, e):
        for i, (x1, y1, x2, y2) in enumerate(self.layout()):
            if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                self.selected = i

    def start_selected(self):
        self.app.start_game(self.selected + 1, self.player_choice, self.app.port)

    def set_players(self, n):
        self.player_choice = n

    def rainbow_title(self, cx, y, text, size, now):
        """Elke letter een eigen kleur en een eigen wiebel."""
        sz = max(8, int(size * self.scale()))
        if sz not in self._fm:
            self._fm[sz] = tkfont.Font(family=FONT, size=sz, weight="bold")
        f = self._fm[sz]
        widths = [f.measure(ch) for ch in text]
        x = cx - sum(widths) / 2
        for i, ch in enumerate(text):
            yy = y + math.sin(now * 3 + i * 0.6) * 7
            self.canvas.create_text(x + 3, yy + 4, text=ch, anchor="w", fill=darken(self.bg[0], 0.4), font=(FONT, sz, "bold"))
            self.canvas.create_text(x, yy, text=ch, anchor="w", fill=RAINBOW[i % len(RAINBOW)], font=(FONT, sz, "bold"))
            x += widths[i]

    def tick(self):
        if not self._screen_alive():
            return
        now = time.time()
        self.state = self._current_state()

        if self.pressed("OMHOOG") or self.pressed("OMLAAG"):
            self.selected = (self.selected + 2) % 4
            Sound.play("pop")
        if self.pressed("LINKS") or self.pressed("RECHTS"):
            self.selected = (self.selected // 2) * 2 + ((self.selected % 2) + 1) % 2
            Sound.play("pop")
        if self.pressed("BTN_X"):
            self.player_choice = 2 if self.player_choice == 1 else 1
            Sound.play("click")
        if self.pressed("BTN_A"):
            Sound.play("click")
            self.start_selected()
            return

        for i in range(4):
            target = 1.0 if i == self.selected else 0.0
            self.hover[i] += (target - self.hover[i]) * 0.25

        self.draw(now)
        self.save_prev()
        self.root.after(33, self.tick)

    def draw(self, now):
        c = self.canvas
        w, h = self.get_width(), self.get_height()
        s = self.scale()
        self.begin_frame(now)
        self.draw_controls(with_menu=False)

        self.rainbow_title(w / 2, h * 0.10, "MEGA ARCADE", 40, now)
        c.create_text(w / 2, h * 0.19, text="Kies een spel en speel mee! 🎉", fill="white", font=self.font(16))

        # Aantal spelers
        pw, ph, py = 175 * s, 46 * s, h * 0.27
        for n, label, xs in ((1, "👤 1 Speler", w / 2 - pw - 8), (2, "👥 2 Spelers", w / 2 + 8)):
            sel = self.player_choice == n
            self.draw_button(xs, py, xs + pw, py + ph, label, "#ffca3a" if sel else "#7b3fa3",
                             lambda n=n: self.set_players(n), size=14, fg=DARK if sel else "white")

        # Spelkaarten
        for i, (x1, y1, x2, y2) in enumerate(self.layout()):
            g = GAMES[i + 1]
            hv = self.hover[i]
            grow = 7 * hv
            x1, y1, x2, y2 = x1 - grow, y1 - grow, x2 + grow, y2 + grow
            self.rrect(x1 + 5, y1 + 8, x2 + 5, y2 + 8, 28, fill=darken(g["color"], 0.5))
            self.rrect(x1, y1, x2, y2, 28, fill=lerp_color(g["color"], "#ffffff", 0.12 * hv),
                       outline="white" if hv > 0.5 else lighten(g["color"], 0.4), width=5 if hv > 0.5 else 3)
            ch = y2 - y1
            bob = math.sin(now * 5) * 5 * hv
            c.create_oval(x1 + 14, y1 + ch * 0.15, x1 + 14 + ch * 0.7, y1 + ch * 0.85,
                          fill=lighten(g["color"], 0.4), outline="")
            c.create_text(x1 + 14 + ch * 0.35, (y1 + y2) / 2 + bob, text=g["icon"],
                          font=self.font(int(ch * 0.28), emoji=True))
            tx = x1 + ch * 0.85 + 22
            c.create_text(tx, y1 + ch * 0.38, text=g["name"], anchor="w", fill="white", font=self.font(19))
            c.create_text(tx, y1 + ch * 0.66, text=g["desc"], anchor="w", fill=lighten(g["color"], 0.8),
                          font=self.font(12, bold=False))
            self.buttons.append((x1, y1, x2, y2, self.start_selected_i(i)))

        self.draw_button(w - 140, h - 50, w - 14, h - 8, "❌ Stop", "#e63946", self.root.destroy, size=12)
        c.create_text(20, h - 28, text="⬅️➡️⬆️⬇️ + A  of klik op een spel", anchor="w", fill="white",
                      font=self.font(11))

    def start_selected_i(self, i):
        def go():
            self.selected = i
            self.start_selected()
        return go


# ---------------- Spel 1: Sterrenjacht ----------------
class InputTestGame(BaseGame):
    """Vang 10 sterren met je raket!"""
    TARGET = 10

    def __init__(self, root, app, players=1):
        super().__init__(root, app, theme=1)
        self.restart()
        self.tick()

    def restart(self):
        self.score = 0
        self.px, self.py = self.get_width() / 2, (self.get_height() + HUD_H) / 2
        self.goal = self._new_goal()
        self.boost_until = 0.0
        self.moving = False
        self.flash_msg = "Vang de sterren! ⭐"
        self.flash_until = time.time() + 2.0

    def _new_goal(self):
        w, h = self.get_width(), self.get_height()
        m = 60
        return (random.uniform(m, w - m), random.uniform(HUD_H + m + 30, h - m))

    def flash(self, msg, seconds):
        self.flash_msg = msg
        self.flash_until = time.time() + seconds

    def _move_to(self, e):
        w, h = self.get_width(), self.get_height()
        self.px = max(25, min(w - 25, e.x))
        self.py = max(HUD_H + 25, min(h - 25, e.y))

    def on_drag(self, e):
        if not self.ended:
            self._move_to(e)

    def on_click(self, e):
        if not self.ended:
            self._move_to(e)
            self.check_goal_catch()

    def check_goal_catch(self):
        dx, dy = self.px - self.goal[0], self.py - self.goal[1]
        if (dx * dx + dy * dy) ** 0.5 < 60:
            self.score += 1
            self.burst(self.goal[0], self.goal[1], 28, ["#ffca3a", "#ff9f1c", "#ffffff"])
            Sound.play("good")
            if self.score >= self.TARGET:
                self.end_game("Wauw, je bent een sterrenjager! 🌟", "Je ving alle 10 de sterren!", 3)
            else:
                self.flash(random.choice(["Super! ⭐", "Goed gedaan! 🎉", "Yes! +1 ster!"]), 1.0)
                self.goal = self._new_goal()
        else:
            Sound.play("bad")
            self.flash("Bijna! Probeer nog eens 💪", 1.0)

    def tick(self):
        if not self._screen_alive():
            return
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now
        w, h = self.get_width(), self.get_height()
        self.state = self._current_state()

        if self.ended:
            if self.pressed("BTN_A"):
                self.restart_game()
        else:
            if self.pressed("BTN_A"):
                self.check_goal_catch()
            if self.pressed("BTN_B"):
                self.boost_until = now + 3.0
                self.flash("TURBO! ⚡", 1.5)
            if self.pressed("BTN_X"):
                self.px, self.py = w / 2, (h + HUD_H) / 2
                self.flash("Terug naar het midden!", 1.0)
            if self.pressed("BTN_Y"):
                self.score = 0
                self.flash("Opnieuw beginnen!", 1.0)

            dx = self.state["RECHTS"] - self.state["LINKS"]
            dy = self.state["OMLAAG"] - self.state["OMHOOG"]
            if dx and dy:
                dx *= 0.707
                dy *= 0.707
            speed = 380 * 2.2 if now < self.boost_until else 380
            self.px += dx * speed * dt
            self.py += dy * speed * dt
            self.px = max(25, min(w - 25, self.px))
            self.py = max(HUD_H + 25, min(h - 25, self.py))
            self.moving = bool(dx or dy)
            if self.moving:
                self.sparkle(self.px - 10, self.py + 12, random.choice(["#ffca3a", "#ff9f1c", "#ffffff"]))

        self.update_particles(dt, now)
        self.draw(now)
        self.save_prev()
        self.root.after(30, self.tick)

    def draw(self, now):
        c = self.canvas
        w, h = self.get_width(), self.get_height()
        self.begin_frame(now)
        self.draw_hud("🌟 Sterrenjacht")

        # Voortgang: 10 sterretjes
        sx0 = w / 2 - self.TARGET * 17
        for i in range(self.TARGET):
            c.create_text(sx0 + i * 34 + 17, HUD_H + 24, text="⭐" if i < self.score else "☆",
                          fill="#ffca3a", font=self.font(18, emoji=True))

        # De ster
        gx, gy = self.goal
        pulse = 28 + 6 * math.sin(now * 5)
        c.create_oval(gx - pulse - 10, gy - pulse - 10, gx + pulse + 10, gy + pulse + 10,
                      fill="#8a6bff", outline="")
        c.create_oval(gx - pulse, gy - pulse, gx + pulse, gy + pulse, fill="#ffe08a", outline="white", width=3)
        c.create_text(gx, gy + math.sin(now * 4) * 3, text="⭐", font=self.font(26, emoji=True))

        # De raket
        boosting = now < self.boost_until
        if boosting:
            c.create_oval(self.px - 36, self.py - 36, self.px + 36, self.py + 36, fill="#ff7eb6", outline="white", width=2)
        else:
            c.create_oval(self.px - 30, self.py - 30, self.px + 30, self.py + 30, fill="#4cc9f0", outline="white", width=2)
        c.create_text(self.px, self.py, text="🚀", font=self.font(26, emoji=True))
        if boosting:
            c.create_text(self.px, self.py - 50, text="⚡ TURBO!", fill="#ffe14d", font=self.font(13))

        self.draw_particles()

        if now < self.flash_until and not self.ended:
            fy = h * 0.82
            self.rrect(w / 2 - 190, fy - 26, w / 2 + 190, fy + 26, 26, fill="white", outline="#ff9f1c", width=3)
            c.create_text(w / 2, fy, text=self.flash_msg, fill=DARK, font=self.font(15))

        self.draw_hint("🖱️ Sleep en klik op de ster  ·  A: vangen  ·  B: turbo  ·  X: midden  ·  Y: score op 0")
        if self.ended:
            self.draw_end(now)


# ---------------- Spel 2: Pong ----------------
class PongGame(BaseGame):
    """Wie scoort als eerste 5 punten?"""

    def __init__(self, root, app, players=1):
        super().__init__(root, app, theme=2)
        self.players = players
        self.paddle_h, self.paddle_w = 95, 14
        self.restart()
        self.tick()

    def restart(self):
        self.score1 = self.score2 = 0
        self.p1_y = self.p2_y = (self.get_height() + HUD_H) / 2
        self.trail = []
        self.winner = None
        self.reset_ball(random.choice((1, 2)))

    def on_motion(self, e):
        if not self.ended:
            h = self.get_height()
            self.p1_y = max(HUD_H + self.paddle_h / 2, min(h - self.paddle_h / 2, e.y))

    def reset_ball(self, scorer):
        w, h = self.get_width(), self.get_height()
        self.ball_x, self.ball_y = w / 2, (h + HUD_H) / 2
        self.ball_vx = 380 * (-1 if scorer == 1 else 1)
        self.ball_vy = random.uniform(-250, 250)
        self.trail = []

    def tick(self):
        if not self._screen_alive():
            return
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now
        w, h = self.get_width(), self.get_height()
        self.state = self._current_state()
        ph, pw = self.paddle_h, self.paddle_w

        if self.ended:
            if self.pressed("BTN_A"):
                self.restart_game()
        else:
            dy1 = self.state["OMLAAG"] - self.state["OMHOOG"]
            self.p1_y += dy1 * 420 * dt
            if self.players == 1:
                if self.ball_y < self.p2_y - 8:
                    self.p2_y -= 320 * dt
                elif self.ball_y > self.p2_y + 8:
                    self.p2_y += 320 * dt
            else:
                self.p2_y += (self.state["BTN_Y"] - self.state["BTN_X"]) * 420 * dt
            self.p1_y = max(HUD_H + ph / 2, min(h - ph / 2, self.p1_y))
            self.p2_y = max(HUD_H + ph / 2, min(h - ph / 2, self.p2_y))

            self.ball_x += self.ball_vx * dt
            self.ball_y += self.ball_vy * dt
            self.trail.append((self.ball_x, self.ball_y))
            self.trail = self.trail[-9:]

            # Vaste richting kiezen (abs) i.p.v. omdraaien, zodat de bal
            # nooit langs de rand kan blijven "trillen".
            if self.ball_y - 10 <= HUD_H + 28:   # bovenrand (onder de score-bolletjes)
                self.ball_y = HUD_H + 38
                self.ball_vy = abs(self.ball_vy)
            elif self.ball_y + 10 >= h:
                self.ball_y = h - 10
                self.ball_vy = -abs(self.ball_vy)

            p1_x, p2_x = 45, w - 45
            if (self.ball_x - 10 <= p1_x + pw / 2) and (p1_x - pw / 2 <= self.ball_x + 10) and self.ball_vx < 0:
                if abs(self.ball_y - self.p1_y) <= ph / 2 + 10:
                    self.ball_x = p1_x + pw / 2 + 10
                    self.ball_vx = min(820, abs(self.ball_vx) * 1.06)
                    self.ball_vy = (self.ball_y - self.p1_y) / (ph / 2) * 360
                    Sound.play("pop")
                    self.burst(self.ball_x, self.ball_y, 6, ["#ffffff", "#2ec4b6"])
            if (self.ball_x + 10 >= p2_x - pw / 2) and (p2_x + pw / 2 >= self.ball_x - 10) and self.ball_vx > 0:
                if abs(self.ball_y - self.p2_y) <= ph / 2 + 10:
                    self.ball_x = p2_x - pw / 2 - 10
                    self.ball_vx = -min(820, abs(self.ball_vx) * 1.06)
                    self.ball_vy = (self.ball_y - self.p2_y) / (ph / 2) * 360
                    Sound.play("pop")
                    self.burst(self.ball_x, self.ball_y, 6, ["#ffffff", "#ffca3a"])

            if self.ball_x < 0:
                self.score2 += 1
                Sound.play("bad")
                if self.score2 >= 5:
                    if self.players == 1:
                        self.end_game("De computer wint! 🤖", "Goed gespeeld! Probeer nog eens!", 1, win=False)
                    else:
                        self.end_game("Speler 2 wint! 🎉", "Geweldig gespeeld!", 3)
                else:
                    self.reset_ball(2)
            elif self.ball_x > w:
                self.score1 += 1
                Sound.play("good")
                if self.score1 >= 5:
                    self.end_game("Speler 1 wint! 🎉", "Geweldig gespeeld!", 3)
                else:
                    self.reset_ball(1)

        self.update_particles(dt, now)
        self.draw(now)
        self.save_prev()
        self.root.after(30, self.tick)

    def draw(self, now):
        c = self.canvas
        w, h = self.get_width(), self.get_height()
        self.begin_frame(now)
        self.draw_hud("🏓 Pong")

        # Score: 5 bolletjes per speler
        for i in range(5):
            for xx, sc, col in ((50 + i * 26, self.score1, "#ffca3a"), (w - 50 - i * 26, self.score2, "#ff7eb6")):
                c.create_oval(xx - 9, HUD_H + 14, xx + 9, HUD_H + 32, fill=col if sc > i else "", outline="white", width=2)

        for y in range(HUD_H + 42, int(h), 30):
            c.create_line(w / 2, y, w / 2, y + 15, fill=lighten(self.bg[1], 0.5), width=4)

        # Paddles (afgerond) en bal met staartje
        p1c = "#ffca3a"
        p2c = "#ff7eb6" if self.players == 2 else "#4cc9f0"
        pw, ph = self.paddle_w, self.paddle_h
        self.rrect(45 - pw / 2, self.p1_y - ph / 2, 45 + pw / 2, self.p1_y + ph / 2, 7, fill=p1c, outline="white", width=2)
        self.rrect(w - 45 - pw / 2, self.p2_y - ph / 2, w - 45 + pw / 2, self.p2_y + ph / 2, 7, fill=p2c, outline="white", width=2)
        for i, (tx, ty) in enumerate(self.trail):
            r = 3 + i * 0.8
            c.create_oval(tx - r, ty - r, tx + r, ty + r, fill=lighten("#ffe14d", 0.3 - i * 0.03), outline="")
        c.create_oval(self.ball_x - 13, self.ball_y - 13, self.ball_x + 13, self.ball_y + 13, fill="#ffe14d", outline="")
        c.create_oval(self.ball_x - 10, self.ball_y - 10, self.ball_x + 10, self.ball_y + 10, fill="white", outline="#ff9f1c", width=2)

        self.draw_particles()
        self.draw_hint("Speler 1: muis of ⬆️⬇️" + ("  ·  Speler 2: X-knop ⬆️ / Y-knop ⬇️ (toets 4 / 3)" if self.players == 2 else "  ·  De computer speelt rechts"))
        if self.ended:
            self.draw_end(now)


# ---------------- Spel 3: Vier op een Rij ----------------
class ConnectFourGame(BaseGame):
    """Maak als eerste vier op een rij!"""
    P1, P2 = "#ffd23f", "#ef476f"

    def __init__(self, root, app, players=1):
        super().__init__(root, app, theme=3)
        self.players = players
        self.cols, self.rows = 7, 6
        self.restart()
        self.tick()

    def restart(self):
        self.board = [[0] * self.rows for _ in range(self.cols)]
        self.turn = 1
        self.cursor_col = 3
        self.winner = None
        self.winning_coords = []
        self.anim = {}               # (kolom, rij) -> starttijd van de val-animatie
        self.ai_token = 0

    def layout(self):
        w, h = self.get_width(), self.get_height()
        cell = min((w - 40) / self.cols, (h - HUD_H - 60) / 6.9, 92)
        x0 = (w - cell * self.cols) / 2
        y0 = HUD_H + cell * 0.95
        return cell, x0, y0

    def on_motion(self, e):
        if self.ended or self.winner or (self.players == 1 and self.turn != 1):
            return
        cell, x0, _ = self.layout()
        if x0 <= e.x <= x0 + cell * self.cols:
            self.cursor_col = int((e.x - x0) / cell)

    def on_click(self, e):
        if self.ended or self.winner or (self.players == 1 and self.turn != 1):
            return
        cell, x0, y0 = self.layout()
        if x0 <= e.x <= x0 + cell * self.cols and y0 - cell <= e.y <= y0 + cell * self.rows:
            self.cursor_col = int((e.x - x0) / cell)
            self.human_drop()

    def human_drop(self):
        if self.drop_stone(self.cursor_col, self.turn) and self.players == 1 and not self.winner:
            self.ai_token += 1
            tok = self.ai_token
            self.root.after(650, lambda: self.ai_move(tok))

    def check_win(self):
        b = self.board
        for c in range(self.cols):
            for r in range(self.rows):
                p = b[c][r]
                if p == 0:
                    continue
                if c + 3 < self.cols and all(b[c + i][r] == p for i in range(4)):
                    return p, [(c + i, r) for i in range(4)]
                if r + 3 < self.rows and all(b[c][r + i] == p for i in range(4)):
                    return p, [(c, r + i) for i in range(4)]
                if c + 3 < self.cols and r + 3 < self.rows and all(b[c + i][r + i] == p for i in range(4)):
                    return p, [(c + i, r + i) for i in range(4)]
                if c + 3 < self.cols and r - 3 >= 0 and all(b[c + i][r - i] == p for i in range(4)):
                    return p, [(c + i, r - i) for i in range(4)]
        return 0, []

    def landing_row(self, col):
        for r in range(self.rows - 1, -1, -1):
            if self.board[col][r] == 0:
                return r
        return None

    def drop_stone(self, col, player):
        r = self.landing_row(col)
        if r is None:
            Sound.play("bad")
            return False
        self.board[col][r] = player
        self.anim[(col, r)] = time.time()
        Sound.play("pop")
        w, coords = self.check_win()
        if w:
            self.winner, self.winning_coords = w, coords
            if self.players == 1 and w == 2:
                self.end_game("De computer wint! 🤖", "Goed geprobeerd! Probeer nog eens!", 1, win=False)
            else:
                name = "Speler 1" if w == 1 else "Speler 2"
                self.end_game(f"{name} wint! 🎉", "Vier op een rij! Super!", 3)
        elif all(self.board[c][0] != 0 for c in range(self.cols)):
            self.winner = 3
            self.end_game("Gelijkspel! 🤝", "Allebei goed gespeeld!", 2, win=False)
        else:
            self.turn = 2 if self.turn == 1 else 1
        return True

    def ai_move(self, token=None):
        if (token is not None and token != self.ai_token) or self.winner or self.turn != 2 or not self._screen_alive():
            return
        for who in (2, 1):                    # 1e: zelf winnen, 2e: blokkeren
            for c in range(self.cols):
                r = self.landing_row(c)
                if r is None:
                    continue
                self.board[c][r] = who
                w, _ = self.check_win()
                self.board[c][r] = 0
                if w == who:
                    self.drop_stone(c, 2)
                    return
        valid = [c for c in range(self.cols) if self.board[c][0] == 0]
        if valid:
            self.drop_stone(random.choice(valid), 2)

    def tick(self):
        if not self._screen_alive():
            return
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now
        self.state = self._current_state()

        if self.ended:
            if self.pressed("BTN_A"):
                self.restart_game()
        elif self.turn == 1:
            if self.pressed("LINKS"):
                self.cursor_col = (self.cursor_col - 1) % self.cols
            if self.pressed("RECHTS"):
                self.cursor_col = (self.cursor_col + 1) % self.cols
            if self.pressed("BTN_A"):
                self.human_drop()
        elif self.players == 2:
            if self.pressed("BTN_X"):
                self.cursor_col = (self.cursor_col - 1) % self.cols
            if self.pressed("BTN_Y"):
                self.cursor_col = (self.cursor_col + 1) % self.cols
            if self.pressed("BTN_A"):
                self.drop_stone(self.cursor_col, 2)

        self.update_particles(dt, now)
        self.draw(now)
        self.save_prev()
        self.root.after(33, self.tick)

    def draw(self, now):
        c = self.canvas
        w, h = self.get_width(), self.get_height()
        self.begin_frame(now)
        self.draw_hud("🔴 Vier op een Rij")
        cell, x0, y0 = self.layout()

        # Wie is er aan de beurt?
        if not self.winner:
            who = "Jij" if self.turn == 1 and self.players == 1 else ("Computer" if self.turn == 2 and self.players == 1 else f"Speler {self.turn}")
            col = self.P1 if self.turn == 1 else self.P2
            self.rrect(16, HUD_H + 12, 190, HUD_H + 52, 20, fill="white", outline=col, width=4)
            c.create_oval(26, HUD_H + 22, 46, HUD_H + 42, fill=col, outline="")
            c.create_text(58, HUD_H + 32, text=who, anchor="w", fill=DARK, font=self.font(13))
            # Hupsende steen boven de gekozen kolom
            if not (self.players == 1 and self.turn == 2):
                cx = x0 + self.cursor_col * cell + cell / 2
                cy = y0 - cell * 0.45 + math.sin(now * 6) * 5
                rr = cell * 0.36
                c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=col, outline="white", width=3)

        # Bord
        bw, bh = cell * self.cols, cell * self.rows
        self.rrect(x0 + 5, y0 + 8, x0 + bw + 5, y0 + bh + 8, 24, fill="#0b2a73")
        self.rrect(x0 - 8, y0 - 8, x0 + bw + 8, y0 + bh + 8, 24, fill="#2563eb", outline="#93c5fd", width=3)
        rr = cell * 0.4
        for col in range(self.cols):
            for row in range(self.rows):
                cx = x0 + col * cell + cell / 2
                cy = y0 + row * cell + cell / 2
                c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill="#15348f", outline="#1d4ed8", width=2)
                val = self.board[col][row]
                if not val:
                    continue
                t0 = self.anim.get((col, row), 0)
                p = min(1.0, (now - t0) / (0.12 + 0.05 * (row + 1)))
                cy -= (1 - p) ** 2 * (row + 2) * cell
                color = self.P1 if val == 1 else self.P2
                win = (col, row) in self.winning_coords
                r2 = rr + (3 * math.sin(now * 8) if win else 0)
                c.create_oval(cx - r2, cy - r2, cx + r2, cy + r2, fill=color,
                              outline="white" if win else darken(color, 0.25), width=4 if win else 2)
                c.create_oval(cx - r2 * 0.6, cy - r2 * 0.6, cx + r2 * 0.1, cy + r2 * 0.1, fill=lighten(color, 0.35), outline="")

        self.draw_particles()
        if self.turn == 1 or self.players == 2:
            hint = "⬅️➡️ kies kolom  ·  A of klik: laat vallen" if self.turn == 1 else "Speler 2: X / Y kiezen kolom  ·  A: laat vallen"
        else:
            hint = "De computer denkt na... 🤔"
        self.draw_hint(hint)
        if self.ended:
            self.draw_end(now)


# ---------------- Spel 4: Space Invaders ----------------
class SpaceInvadersGame(BaseGame):
    """Schiet alle aliens weg voordat ze landen!"""
    ROW_COLORS = ["#ff6b6b", "#ffd23f", "#6bff95", "#6bd4ff"]

    def __init__(self, root, app, players=1):
        super().__init__(root, app, theme=4)
        self.restart()
        self.tick()

    def restart(self):
        w = self.get_width()
        self.score = 0
        self.ship_x = w / 2
        self.ship_y = self.get_height() - 35
        self.bullets = []
        self.alien_dir = 1
        self.alien_speed = 35
        self.aliens = [{"x": w / 2 - 3.5 * 75 + c * 75, "y": HUD_H + 60 + r * 45, "alive": True, "row": r}
                       for r in range(4) for c in range(8)]

    def shoot(self):
        if not self.ended:
            self.bullets.append([self.ship_x, self.ship_y - 20])
            Sound.play("pop")

    def on_click(self, e):
        self.shoot()

    def tick(self):
        if not self._screen_alive():
            return
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now
        w, h = self.get_width(), self.get_height()
        self.ship_y = h - 35
        self.state = self._current_state()

        if self.ended:
            if self.pressed("BTN_A"):
                self.restart_game()
        else:
            if self.pressed("BTN_A"):
                self.shoot()
            self.ship_x += (self.state["RECHTS"] - self.state["LINKS"]) * 380 * dt
            self.ship_x = max(30, min(w - 30, self.ship_x))

            for b in self.bullets[:]:
                b[1] -= 520 * dt
                if b[1] < HUD_H:
                    self.bullets.remove(b)

            edge_hit = False
            for a in self.aliens:
                if not a["alive"]:
                    continue
                a["x"] += self.alien_dir * self.alien_speed * dt
                # Alleen de rand in de looprichting telt, anders draaien ze
                # elk frame opnieuw om (en zakken ze veel te snel).
                if (self.alien_dir > 0 and a["x"] > w - 50) or (self.alien_dir < 0 and a["x"] < 50):
                    edge_hit = True
                if a["y"] >= self.ship_y - 25:
                    self.end_game("Oei! De aliens zijn geland 👾", "Niet erg, probeer nog eens!", 1, win=False)
                    break
            if edge_hit:
                self.alien_dir *= -1
                for a in self.aliens:
                    a["y"] += 15

            for b in self.bullets[:]:
                for a in self.aliens:
                    if a["alive"] and abs(b[0] - a["x"]) < 22 and abs(b[1] - a["y"]) < 18:
                        a["alive"] = False
                        self.score += 100
                        self.burst(a["x"], a["y"], 16, [self.ROW_COLORS[a["row"]], "#ffffff", "#ffca3a"])
                        Sound.play("good")
                        self.bullets.remove(b)
                        break

            if not self.ended and all(not a["alive"] for a in self.aliens):
                self.end_game("Gewonnen! Je bent een held! 🦸", f"Je hebt alle aliens verslagen! Score: {self.score}", 3)

        self.update_particles(dt, now)
        self.draw(now)
        self.save_prev()
        self.root.after(30, self.tick)

    def draw(self, now):
        c = self.canvas
        w, h = self.get_width(), self.get_height()
        self.begin_frame(now)
        self.draw_hud(f"👾 Space Invaders   ⭐ {self.score}")

        # Voortgangsbalk: hoeveel aliens zijn er al weg?
        total = len(self.aliens)
        dead = sum(1 for a in self.aliens if not a["alive"])
        bx1, bx2, by = w / 2 - 150, w / 2 + 150, HUD_H + 20
        self.rrect(bx1, by - 9, bx2, by + 9, 9, fill="#1b2160", outline="white", width=2)
        if dead:
            self.rrect(bx1, by - 9, bx1 + (bx2 - bx1) * dead / total, by + 9, 9, fill="#6bff95")

        # Schip
        c.create_oval(self.ship_x - 26, self.ship_y - 22, self.ship_x + 26, self.ship_y + 22, fill="#4cc9f0", outline="white", width=2)
        c.create_text(self.ship_x, self.ship_y, text="🚀", font=self.font(22, emoji=True))

        # Kogels
        for bx_, by_ in self.bullets:
            c.create_oval(bx_ - 7, by_ - 10, bx_ + 7, by_ + 10, fill="#ffe14d", outline="")
            c.create_oval(bx_ - 3, by_ - 7, bx_ + 3, by_ + 7, fill="white", outline="")

        # Aliens (wiebelen zachtjes)
        for a in self.aliens:
            if a["alive"]:
                y = a["y"] + math.sin(now * 4 + a["x"] * 0.05) * 3
                c.create_oval(a["x"] - 22, y - 18, a["x"] + 22, y + 18, fill=self.ROW_COLORS[a["row"]], outline="white", width=2)
                c.create_text(a["x"], y, text="👾", font=self.font(15, emoji=True))

        self.draw_particles()
        self.draw_hint("⬅️➡️ bewegen  ·  A of klik: schieten")
        if self.ended:
            self.draw_end(now)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
