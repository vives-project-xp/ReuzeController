# =================================================================
# MEGA ARCADE - KIDS EDITIE
# Hoofdmenu, Sterrenjacht, Pong, Vier op een Rij en Space Invaders.
#
# - Werkt met de Mega Controller (Master: 8 knoppen, Slave: Start/Select)
#   EN met toetsenbord/muis tegelijk.
# - Elk spel begint met een "Zo speel je"-kaart die toont welke knop wat doet.
# - Onderaan staat tijdens het spelen altijd een knoppenbalk; de knoppen
#   lichten daar op als je ze indrukt.
# - Start = pauze, Select = terug naar het menu (vanuit pauze/eindscherm).
# - Records (snelste Sterrenjacht, hoogste Space Invaders-score) worden
#   bewaard in mega_arcade_records.json naast dit bestand.
#
# Installatie:  pip install pyserial   (alleen nodig voor de Arduino)
# Vorige versie: archief/spel/mega_arcade_kids_backup_2026-12-07.py
# =================================================================

import json
import math
import queue
import random
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import ttk

try:
    import winsound  # geluid (alleen Windows); op andere systemen blijft het stil
except ImportError:
    winsound = None

# ---------------- Instellingen ----------------
# Volgorde = volgorde in de "S ..."-regel van de Arduino (zie master.ino)
SENSOR_NAMES = ["OMLAAG", "LINKS", "OMHOOG", "RECHTS", "BTN_B", "BTN_A", "BTN_Y", "BTN_X", "START", "SELECT"]
W, H = 960, 660          # start-resolutie van het speelveld
HUD_H = 70               # hoogte van de titelbalk bovenaan
LEGEND_H = 52            # hoogte van de knoppenbalk onderaan
FRAME_MS = 30            # ±33 beelden per seconde
BAUD = 115200
RECORDS_FILE = Path(__file__).with_name("mega_arcade_records.json")

# ---------------- Stijl (centraal) ----------------
FONT = "Segoe UI"               # wordt in setup_fonts() gecontroleerd
FONT_TITLE = "Segoe UI Black"
EMOJI = "Segoe UI Emoji"
DARK = "#1f2937"
MUTED = "#6b7280"
CONFETTI = ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93", "#ff9f1c", "#ff7eb6"]
RAINBOW = ["#ff595e", "#ff9f1c", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93"]

# Kleur en tekst van de knoppen zoals ze op het scherm getoond worden.
# Tip: geef de kleuren hier dezelfde kleur als de echte knoppen op de controller!
BTN_STYLE = {
    "BTN_A": ("A", "#22c55e"),
    "BTN_B": ("B", "#ef4444"),
    "BTN_X": ("X", "#3b82f6"),
    "BTN_Y": ("Y", "#f59e0b"),
    "START": ("START", "#475569"),
    "SELECT": ("SELECT", "#475569"),
}
# Pijl-"chips": welke richtingen er in één chip getoond worden
DIR_CHIPS = {
    "UPDOWN": ("OMHOOG", "OMLAAG"),
    "LEFTRIGHT": ("LINKS", "RECHTS"),
    "DPAD": ("LINKS", "OMHOOG", "OMLAAG", "RECHTS"),
}

# Toetsenbord -> controllerknop (kleine letters; hoofdletters worden omgezet)
KEYMAP = {
    "Up": "OMHOOG", "w": "OMHOOG",
    "Down": "OMLAAG", "s": "OMLAAG",
    "Left": "LINKS", "a": "LINKS",
    "Right": "RECHTS", "d": "RECHTS",
    "space": "BTN_A", "Return": "BTN_A", "2": "BTN_A",
    "1": "BTN_B", "3": "BTN_Y", "4": "BTN_X",
    "p": "START", "m": "SELECT",
}
KEYBOARD_HINT = ("Toetsenbord: pijltjes/WASD = richting · spatie = A · 1 = B · 3 = Y · 4 = X · "
                 "P = Start · M = Select · Esc = pauze/menu · F11 = volledig scherm")

# Per spel: naam, icoon, kleur, achtergrond (boven, onder), korte uitleg, aantal spelers
GAMES = {
    0: dict(name="Mega Arcade", icon="🎮", color="#ff7eb6", bg=("#3b1a78", "#c2468f"), desc="", players=""),
    1: dict(name="Sterrenjacht", icon="🌟", color="#ff9f1c", bg=("#1b1464", "#6d45d6"),
            desc="Vang alle sterren!", players="1 speler"),
    2: dict(name="Pong", icon="🏓", color="#14b8a6", bg=("#0b5d45", "#3cc995"),
            desc="Sla de bal terug!", players="1 of 2 spelers"),
    3: dict(name="Vier op een Rij", icon="🔴", color="#ef476f", bg=("#1d3fbf", "#6bb5f5"),
            desc="Maak er vier op een rij!", players="1 of 2 spelers"),
    4: dict(name="Space Invaders", icon="👾", color="#8338ec", bg=("#060b33", "#2a35a0"),
            desc="Schiet de aliens!", players="1 speler"),
}

SOUNDS = {
    "click": [(520, 40)],
    "pop": [(700, 45)],
    "tick": [(600, 60)],
    "go": [(880, 160)],
    "good": [(660, 60), (880, 100)],
    "bad": [(330, 130)],
    "win": [(523, 90), (659, 90), (784, 90), (1047, 240)],
    "lose": [(392, 140), (330, 140), (262, 240)],
}


class Sound:
    """Geluidseffecten via één achtergrondthread (met mute-knop).

    winsound.Beep blokkeert, dus alles loopt via een wachtrij. Staan er nog
    oude geluiden te wachten, dan worden die overgeslagen: zo loopt het
    geluid nooit achter op het beeld.
    """
    muted = False
    _q = None

    @classmethod
    def _worker(cls):
        while True:
            kind = cls._q.get()
            for f, d in SOUNDS.get(kind, []):
                try:
                    winsound.Beep(f, d)
                except Exception:
                    break

    @classmethod
    def play(cls, kind):
        if cls.muted or winsound is None:
            return
        if cls._q is None:
            cls._q = queue.Queue()
            threading.Thread(target=cls._worker, daemon=True).start()
        try:
            while True:
                cls._q.get_nowait()
        except queue.Empty:
            pass
        cls._q.put(kind)


# ---------------- Lettertypes en kleuren ----------------
_FONT_OBJS = {}


def setup_fonts(root):
    """Kies nette lettertypes die op deze computer bestaan."""
    global FONT, FONT_TITLE
    fams = set(tkfont.families(root))
    if FONT not in fams:
        FONT = "Arial" if "Arial" in fams else "Helvetica"
    if FONT_TITLE not in fams:
        FONT_TITLE = FONT


def text_width(text, fnt):
    """Breedte van een tekst in pixels voor een font-tuple (familie, grootte, gewicht)."""
    f = _FONT_OBJS.get(fnt)
    if f is None:
        f = _FONT_OBJS[fnt] = tkfont.Font(family=fnt[0], size=fnt[1], weight=fnt[2])
    return f.measure(text)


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


def fmt_sec(t):
    """12.34 -> '12,3' (Nederlandse komma)."""
    return f"{t:.1f}".replace(".", ",")


# ---------------- Records ----------------
class Records:
    """Beste resultaten, bewaard in een klein JSON-bestand."""

    def __init__(self, path=RECORDS_FILE):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(self.data, dict):
                self.data = {}
        except Exception:
            self.data = {}

    def get(self, key):
        return self.data.get(key)

    def submit(self, key, value, lower_is_better=False):
        """Sla op als het beter is dan het oude record. Geeft True bij een nieuw record."""
        old = self.data.get(key)
        better = old is None or (value < old if lower_is_better else value > old)
        if better:
            self.data[key] = value
            try:
                self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            except Exception:
                pass             # geen schrijfrechten? Dan alleen voor deze sessie.
        return better


# ---------------- Arduino ----------------
def list_port_names():
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [p.device for p in list_ports.comports()]


def detect_default_port():
    """Zoek automatisch naar de Arduino-poort."""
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
    """Leest de knoppen in een achtergrondthread vanaf de Arduino.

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
        self.has_start_select = False   # True zodra de Master 10 knoppen stuurt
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
                parts = raw.decode("utf-8", "replace").strip().split()
                # 9 delen = losse Nano (8 knoppen), 11 delen = Master + BLE Slave (+ Start/Select)
                if parts and parts[0] == "S" and len(parts) in (9, 11):
                    bits = parts[1:]
                    if all(b in ("0", "1") for b in bits):
                        with self._lock:
                            for name, b in zip(SENSOR_NAMES, bits):
                                self.state[name] = 1 if b == "1" else 0
                            self.has_start_select = len(bits) == 10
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
        setup_fonts(root)
        self.root.title("Mega Arcade")
        self.root.geometry(f"{W}x{H + 45}")
        self.root.minsize(720, 560)
        self.port = None
        self.reader = None
        self.current_screen = None
        self.records = Records()
        self.keys = set()          # ingedrukte toetsen (gedeeld tussen schermen)
        self.fullscreen = False
        root.bind("<F11>", lambda e: self.toggle_fullscreen())
        root.bind("<FocusOut>", lambda e: self.keys.clear())   # geen "hangende" toetsen na alt-tab
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.show_main_menu()       # zoekt zelf de Arduino-poort

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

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

    def _switch(self, factory):
        if self.current_screen:
            self.current_screen.destroy()
        self.current_screen = None
        self.current_screen = factory()

    def show_main_menu(self):
        # Nog geen controller? Misschien is de Arduino intussen ingeplugd.
        if self.reader is None:
            port = detect_default_port()
            if port:
                self.port = port
                self.set_port(port)
        self._switch(lambda: MainMenu(self.root, self))

    def start_game(self, game_type, players):
        classes = {1: StarCatchGame, 2: PongGame, 3: ConnectFourGame, 4: SpaceInvadersGame}
        self._switch(lambda: classes[game_type](self.root, self, players))

    def quit(self):
        if self.reader:
            self.reader.close()
        self.root.destroy()


# ---------------- Basis voor alle schermen ----------------
class BaseGame:
    """Gedeelde basis: achtergrond, HUD, knoppenbalk, uitleg, pauze, confetti en eindscherm.

    Een spel doorloopt deze fases:
        intro  -> "Zo speel je"-kaart (A = beginnen)
        countdown -> 3, 2, 1 ... (alleen bij snelle spellen)
        play   -> spelen (Start = pauze)
        paused -> pauzekaart (A = verder, B/Select = menu)
        ended  -> eindscherm (A = opnieuw, B/Select = menu)
    Een spel hoeft alleen reset(), update(), draw_game() en player_controls() te maken.
    """
    THEME = 0
    COUNTDOWN = True
    GOAL = ""

    def __init__(self, root, app, players=1):
        self.root = root
        self.app = app
        self.players = players
        self.reader = app.reader
        self.theme = GAMES[self.THEME]
        self.accent = self.theme["color"]
        self.bg = self.theme["bg"]

        self.phase = "intro"
        self.last_tick = time.time()
        self.mouse = (-1, -1)
        self.buttons = []          # klikbare knoppen van het huidige beeld
        self.particles = []        # confetti / sterretjes
        self.rain_until = 0.0
        self.countdown_end = 0.0
        self.go_until = 0.0
        self._last_count = None
        self.flash_msg = ""
        self.flash_until = 0.0
        self.end_title = self.end_sub = self.end_extra = ""
        self.end_stars = 3
        self.stars = [(random.random(), random.random(), random.uniform(1.0, 3.0), random.uniform(1.2, 2.8))
                      for _ in range(40)]

        self.container = tk.Frame(root, bg=self.bg[0])
        self.container.pack(fill="both", expand=True)
        self._build_toolbar()
        self.canvas = tk.Canvas(self.container, bg=self.bg[0], highlightthickness=0, takefocus=1)
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<Button-1>", self._on_click)
        root.bind("<KeyPress>", lambda e: self.on_key(e, True))
        root.bind("<KeyRelease>", lambda e: self.on_key(e, False))
        root.bind("<Escape>", lambda e: self.on_escape())
        self.canvas.focus_set()
        root.update_idletasks()    # zodat de afmetingen van het canvas al kloppen

        # Voorkom dat een nog ingedrukte knop meteen een actie triggert
        self.state = self._current_state()
        self.prev_state = dict(self.state)

    # ----- onderbalk (COM-poort) -----
    def _build_toolbar(self):
        tb_bg = "#111827"
        self.toolbar = tk.Frame(self.container, bg=tb_bg, height=45)
        self.toolbar.pack(fill="x", side="bottom")
        lbl = dict(bg=tb_bg, fg="#e5e7eb", font=(FONT, 10))
        tk.Label(self.toolbar, text="Controller-poort:", **lbl).pack(side="left", padx=(12, 4))
        self.cb_var = tk.StringVar()
        self.port_cb = ttk.Combobox(self.toolbar, textvariable=self.cb_var, width=10, state="readonly")
        self.port_cb.pack(side="left", padx=4, pady=8)
        self.port_cb.bind("<<ComboboxSelected>>", lambda e: self.canvas.focus_set())
        btn = dict(relief="flat", font=(FONT, 10, "bold"), padx=10, takefocus=0, cursor="hand2")
        tk.Button(self.toolbar, text="Verbinden", command=self.reconnect, bg="#facc15", fg=DARK,
                  activebackground="#fde047", **btn).pack(side="left", padx=4, pady=8)
        tk.Button(self.toolbar, text="↻", command=self.refresh_ports, bg="#374151", fg="white",
                  activebackground="#4b5563", **btn).pack(side="left", padx=2, pady=8)
        self.status_var = tk.StringVar()
        self.status_lbl = tk.Label(self.toolbar, textvariable=self.status_var, **lbl)
        self.status_lbl.pack(side="left", padx=12)
        tk.Button(self.toolbar, text="⛶ Volledig scherm (F11)", command=self.app.toggle_fullscreen,
                  bg="#374151", fg="white", activebackground="#4b5563", **btn).pack(side="right", padx=10, pady=8)
        self._status_cache = None
        self.refresh_ports()

    def refresh_ports(self):
        ports = list_port_names()
        self.port_cb["values"] = ports
        cur = self.app.port or detect_default_port()
        if cur in ports:
            self.port_cb.set(cur)
        self.canvas_focus()

    def reconnect(self):
        port = self.cb_var.get()
        if port:
            self.app.port = port
            self.app.set_port(port, force=True)
            self.reader = self.app.reader
        self.canvas_focus()

    def canvas_focus(self):
        try:
            self.canvas.focus_set()
        except Exception:
            pass

    def update_status(self):
        """Tekst in de onderbalk alleen aanpassen als er iets veranderd is."""
        r = self.reader
        if r is not None and r.alive:
            extra = "" if r.has_start_select else "  (Start/Select niet gevonden)"
            st = (f"● Controller verbonden ({r.port}){extra}", "#4ade80")
        elif r is not None:
            st = (f"● Wachten op controller op {r.port}…  Toetsenbord werkt ook", "#facc15")
        else:
            st = ("● Geen controller gevonden — speel met toetsenbord en muis", "#facc15")
        if st != self._status_cache:
            self._status_cache = st
            self.status_var.set(st[0])
            self.status_lbl.configure(fg=st[1])

    # ----- afmetingen en lettertypes -----
    def get_width(self):
        w = self.canvas.winfo_width()
        return w if w > 100 else W

    def get_height(self):
        h = self.canvas.winfo_height()
        return h if h > 100 else H

    def field_bottom(self):
        """Onderkant van het speelveld (boven de knoppenbalk)."""
        return self.get_height() - LEGEND_H

    def scale(self):
        return max(0.75, min(1.6, min(self.get_width() / W, self.get_height() / 620)))

    def font(self, size, bold=True, emoji=False, title=False):
        fam = EMOJI if emoji else (FONT_TITLE if title else FONT)
        return (fam, max(7, int(size * self.scale())), "bold" if bold else "normal")

    # ----- invoer -----
    def on_key(self, event, pressed):
        k = event.keysym
        if len(k) == 1:
            k = k.lower()
        if pressed:
            self.app.keys.add(k)
        else:
            self.app.keys.discard(k)

    def on_escape(self):
        if self.phase == "play":
            self.pause()
        else:
            self.go_menu()

    def _current_state(self):
        # Controller en toetsenbord werken tegelijk
        hw = self.reader.get_state() if self.reader is not None else {}
        s = {n: hw.get(n, 0) for n in SENSOR_NAMES}
        for k in self.app.keys:
            name = KEYMAP.get(k)
            if name:
                s[name] = 1
        return s

    def pressed(self, *names):
        """True op het moment dat (één van) de knop(pen) net is ingedrukt."""
        return any(self.state[n] and not self.prev_state[n] for n in names)

    def _screen_alive(self):
        try:
            return bool(self.container.winfo_exists())
        except Exception:
            return False

    # Muis: eerst knoppen op het scherm, dan het spel zelf (alleen tijdens het spelen)
    def mouse_active(self):
        return self.phase == "play"

    def _on_motion(self, e):
        self.mouse = (e.x, e.y)
        if self.mouse_active():
            self.on_motion(e)

    def _on_drag(self, e):
        self.mouse = (e.x, e.y)
        if self.mouse_active():
            self.on_drag(e)

    def _on_click(self, e):
        self.canvas_focus()
        self.mouse = (e.x, e.y)
        for x1, y1, x2, y2, cb in reversed(self.buttons):
            if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                Sound.play("click")
                cb()
                return
        if self.mouse_active():
            self.on_click(e)

    def on_motion(self, e): pass
    def on_drag(self, e): pass
    def on_click(self, e): pass

    # ----- wat een spel zelf invult -----
    def reset(self): pass
    def update(self, dt, now): pass
    def draw_game(self, now): pass

    def player_controls(self):
        """Lijst van (titel, kleur, [(knoppen, uitleg), ...]) per speler."""
        return []

    # ----- fases -----
    def start(self):
        """Eerste keer: spel klaarzetten, uitleg tonen en de lus starten."""
        self.reset()
        self.phase = "intro"
        self.tick()

    def begin_play(self):
        now = time.time()
        if self.COUNTDOWN:
            self.phase = "countdown"
            self.countdown_end = now + 3.0
            self._last_count = None
        else:
            self.phase = "play"
            self.go_until = now + 0.8
            Sound.play("go")
            self.on_play_start(now)

    def on_play_start(self, now):
        """Wordt aangeroepen zodra het spelen echt begint (na het aftellen)."""

    def pause(self):
        if self.phase == "play":
            self.phase = "paused"
            Sound.play("click")

    def resume(self):
        if self.phase == "paused":
            self.phase = "play"
            Sound.play("click")

    def go_menu(self):
        self.app.show_main_menu()

    def restart_game(self):
        self.particles = []
        self.rain_until = 0.0
        self.flash_until = 0.0
        self.reset()
        self.begin_play()

    def end_game(self, title, sub, stars=3, win=True, extra=""):
        self.phase = "ended"
        self.end_title, self.end_sub, self.end_stars, self.end_extra = title, sub, stars, extra
        if win:
            self.celebrate()
        else:
            Sound.play("lose")

    def flash(self, msg, seconds=1.2):
        self.flash_msg = msg
        self.flash_until = time.time() + seconds

    # ----- hoofdlus -----
    def tick(self):
        if not self._screen_alive():
            return
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now
        self.state = self._current_state()

        if self.handle_phase(dt, now):
            return               # scherm is gewisseld (bijv. naar het menu)

        self.update_particles(dt, now)
        self.update_status()
        self.draw(now)
        self.prev_state = dict(self.state)
        self.root.after(FRAME_MS, self.tick)

    def handle_phase(self, dt, now):
        """Knoppen die in elke fase hetzelfde doen. Geeft True als het scherm weg is."""
        ph = self.phase
        if ph == "intro":
            if self.pressed("BTN_A", "START"):
                Sound.play("click")
                self.begin_play()
            elif self.pressed("SELECT"):
                self.go_menu()
                return True
        elif ph == "countdown":
            n = math.ceil(self.countdown_end - now)
            if n != self._last_count and n > 0:
                self._last_count = n
                Sound.play("tick")
            if now >= self.countdown_end:
                self.phase = "play"
                self.go_until = now + 0.8
                Sound.play("go")
                self.on_play_start(now)
        elif ph == "play":
            if self.pressed("START"):
                self.pause()
            else:
                self.update(dt, now)
        elif ph == "paused":
            if self.pressed("BTN_A", "START"):
                self.resume()
            elif self.pressed("BTN_B", "SELECT"):
                self.go_menu()
                return True
        elif ph == "ended":
            if self.pressed("BTN_A", "START"):
                Sound.play("click")
                self.restart_game()
            elif self.pressed("BTN_B", "SELECT"):
                self.go_menu()
                return True
        return False

    def draw(self, now):
        self.begin_frame(now)
        self.draw_game(now)
        self.draw_particles()
        self.draw_flash(now)
        self.draw_hud()
        self.draw_legend()
        if self.phase == "intro":
            self.draw_howto(now, intro=True)
        elif self.phase == "paused":
            self.draw_howto(now, intro=False)
        elif self.phase == "countdown":
            self.draw_countdown(now)
        elif self.phase == "ended":
            self.draw_end(now)
        if self.phase == "play" and now < self.go_until:
            self.draw_go(now)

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
        star_col = lighten(self.bg[1], 0.55)
        for sx, sy, sp, sz in self.stars:
            tw = 0.5 + 0.5 * math.sin(now * sp + sx * 10)
            r = sz * (0.4 + tw)
            x, y = sx * w, sy * h
            c.create_oval(x - r, y - r, x + r, y + r, fill=star_col, outline="")

    def rrect(self, x1, y1, x2, y2, r, **kw):
        """Afgeronde rechthoek."""
        r = max(1, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def draw_panel(self, x1, y1, x2, y2, r=26):
        """Witte kaart met schaduw en een rand in de kleur van het spel."""
        self.rrect(x1 + 6, y1 + 10, x2 + 6, y2 + 10, r, fill=darken(self.bg[0], 0.55))
        self.rrect(x1, y1, x2, y2, r, fill="#fffdf7", outline=self.accent, width=5)

    def dim(self):
        """Speelveld een beetje donkerder maken achter een kaart."""
        w, h = self.get_width(), self.get_height()
        self.canvas.create_rectangle(0, HUD_H, w, h - LEGEND_H, fill="#000000", outline="", stipple="gray50")

    def draw_button(self, x1, y1, x2, y2, text, color, cb, size=15, fg="#ffffff", emoji=False, chip=None):
        """Grote afgeronde knop met hover-effect. Met chip= staat de controllerknop erin."""
        c = self.canvas
        mx, my = self.mouse
        hov = x1 <= mx <= x2 and y1 <= my <= y2
        g = 3 if hov else 0
        r = (y2 - y1) / 2
        self.rrect(x1 - g + 2, y1 - g + 5, x2 + g + 2, y2 + g + 5, r, fill=darken(color, 0.4), outline="")
        self.rrect(x1 - g, y1 - g, x2 + g, y2 + g, r, fill=lighten(color, 0.18) if hov else color,
                   outline=lighten(color, 0.5), width=2)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        fnt = self.font(size, emoji=emoji)
        if chip:
            cs = (y2 - y1) * 0.62
            tw = text_width(text, fnt)
            total = tw + 10 + self.chip_width(chip, cs)
            sx = cx - total / 2
            c.create_text(sx, cy, text=text, anchor="w", fill=fg, font=fnt)
            self.draw_chip(sx + tw + 10, cy, chip, cs)
        else:
            c.create_text(cx, cy, text=text, fill=fg, font=fnt)
        self.buttons.append((x1, y1, x2, y2, cb))

    # ----- controllerknoppen ("chips") -----
    def chip_width(self, key, size):
        if key in DIR_CHIPS:
            return len(DIR_CHIPS[key]) * size * 0.8 + size * 0.3
        if key in ("START", "SELECT"):
            return text_width(BTN_STYLE[key][0], (FONT, -max(7, int(size * 0.36)), "bold")) + size * 0.8
        if key == "MOUSE":
            return size * 1.25
        return size

    def draw_chip(self, x, cy, key, size):
        """Teken een controllerknop. Hij licht op als hij nu ingedrukt is."""
        c = self.canvas
        wd = self.chip_width(key, size)
        r = size / 2
        if key in DIR_CHIPS:
            self.rrect(x, cy - r, x + wd, cy + r, r * 0.55, fill="#1e293b", outline="#cbd5e1", width=2)
            cell = size * 0.8
            for i, d in enumerate(DIR_CHIPS[key]):
                lit = self.state.get(d)
                ccx = x + size * 0.15 + cell * i + cell / 2
                if lit:
                    c.create_oval(ccx - cell * 0.46, cy - cell * 0.46, ccx + cell * 0.46, cy + cell * 0.46,
                                  fill="#facc15", outline="")
                t = size * 0.21
                if d == "OMHOOG":
                    pts = (ccx, cy - t, ccx - t, cy + t * 0.75, ccx + t, cy + t * 0.75)
                elif d == "OMLAAG":
                    pts = (ccx, cy + t, ccx - t, cy - t * 0.75, ccx + t, cy - t * 0.75)
                elif d == "LINKS":
                    pts = (ccx - t, cy, ccx + t * 0.75, cy - t, ccx + t * 0.75, cy + t)
                else:
                    pts = (ccx + t, cy, ccx - t * 0.75, cy - t, ccx - t * 0.75, cy + t)
                c.create_polygon(pts, fill=DARK if lit else "white", outline="")
        elif key == "MOUSE":
            self.rrect(x, cy - r, x + wd, cy + r, r * 0.55, fill="#1e293b", outline="#cbd5e1", width=2)
            c.create_text(x + wd / 2, cy, text="🖱", fill="white", font=(EMOJI, -max(7, int(size * 0.55))))
        else:
            label, col = BTN_STYLE[key]
            lit = self.state.get(key)
            fill = lighten(col, 0.45) if lit else col
            ring = "#facc15" if lit else "white"
            if key in ("START", "SELECT"):
                self.rrect(x, cy - r * 0.8, x + wd, cy + r * 0.8, r * 0.8, fill=fill, outline=ring, width=2)
                c.create_text(x + wd / 2, cy, text=label, fill="white",
                              font=(FONT, -max(7, int(size * 0.36)), "bold"))
            else:
                c.create_oval(x, cy - r, x + size, cy + r, fill=fill, outline=ring, width=3 if lit else 2)
                c.create_text(x + r, cy, text=label, fill="white", font=(FONT, -max(7, int(size * 0.55)), "bold"))
        return wd

    def draw_chips(self, x, cy, keys, size, gap=4):
        for i, k in enumerate(keys):
            x += self.draw_chip(x, cy, k, size) + gap
        return x - gap

    def chips_width(self, keys, size, gap=4):
        return sum(self.chip_width(k, size) for k in keys) + gap * (len(keys) - 1)

    # ----- knoppenbalk onderaan -----
    def legend_segments(self):
        segs = []
        for title, color, rows in self.player_controls():
            if segs:
                segs.append(("sep",))
            if title:
                segs.append(("head", title, color or "white"))
            for keys, text in rows:
                if "MOUSE" not in keys:
                    segs.append(("item", keys, text))
        if segs:
            segs.append(("sep",))
        segs.append(("item", ["START"], "Pauze"))
        return segs

    def draw_legend(self, segs=None):
        """Balk onderaan met alle knoppen van dit scherm. Ingedrukte knoppen lichten op."""
        c = self.canvas
        segs = self.legend_segments() if segs is None else segs
        w, h = self.get_width(), self.get_height()
        y1 = h - LEGEND_H
        cy = y1 + LEGEND_H / 2
        c.create_rectangle(0, y1, w, h, fill="#0f172a", outline="")
        c.create_rectangle(0, y1, w, y1 + 3, fill=self.accent, outline="")

        def measure(f):
            chip, fnt = 28 * f, (FONT, -max(8, int(15 * f)), "bold")
            total = 0
            for sg in segs:
                if sg[0] == "item":
                    total += self.chips_width(sg[1], chip) + 7 + text_width(sg[2], fnt) + 22 * f
                elif sg[0] == "head":
                    total += text_width(sg[1] + ":", fnt) + 10
                else:
                    total += 22 * f
            return total - 22 * f, chip, fnt

        for f in (1.0, 0.9, 0.8, 0.72, 0.64, 0.56):
            total, chip, fnt = measure(f)
            if total <= w - 24:
                break
        x = max(12, (w - total) / 2)
        for sg in segs:
            if sg[0] == "item":
                x = self.draw_chips(x, cy, sg[1], chip) + 7
                c.create_text(x, cy, text=sg[2], anchor="w", fill="white", font=fnt)
                x += text_width(sg[2], fnt) + 22 * f
            elif sg[0] == "head":
                c.create_text(x, cy, text=sg[1] + ":", anchor="w", fill=sg[2], font=fnt)
                x += text_width(sg[1] + ":", fnt) + 10
            else:
                c.create_line(x - 11 * f, cy - 13, x - 11 * f, cy + 13, fill="#475569", width=2)
                x += 22 * f

    # ----- titelbalk -----
    def draw_top_right(self, in_game=True):
        """Menu-, pauze- en geluidsknop plus verbindingsstatus rechtsboven."""
        c = self.canvas
        x = self.get_width() - 14
        y1, y2 = 14, HUD_H - 16
        if in_game:
            self.draw_button(x - 118, y1, x, y2, "🏠 Menu", "#ff9f1c", self.go_menu, size=13)
            x -= 128
            self.draw_button(x - 50, y1, x, y2, "⏸", "#64748b", self.pause, size=14)
            x -= 60
        self.draw_button(x - 50, y1, x, y2, "🔇" if Sound.muted else "🔊", "#3b82f6", self.toggle_mute,
                         size=14, emoji=True)
        x -= 60
        alive = self.reader is not None and self.reader.alive
        txt = "Controller" if alive else "Toetsenbord"
        fnt = (FONT, -13, "bold")
        pw = text_width(txt, fnt) + 34
        self.rrect(x - pw, y1 + 5, x, y2 - 5, 14, fill=darken(self.accent, 0.7), outline="")
        c.create_oval(x - pw + 10, (y1 + y2) / 2 - 5, x - pw + 20, (y1 + y2) / 2 + 5,
                      fill="#22c55e" if alive else "#f59e0b", outline="")
        c.create_text(x - pw + 26, (y1 + y2) / 2, text=txt, anchor="w", fill="white", font=fnt)

    def toggle_mute(self):
        Sound.muted = not Sound.muted

    def draw_hud(self):
        c = self.canvas
        w = self.get_width()
        c.create_rectangle(0, 0, w, HUD_H, fill=darken(self.accent, 0.6), outline="")
        c.create_rectangle(0, HUD_H - 5, w, HUD_H, fill=self.accent, outline="")
        c.create_text(20, HUD_H / 2 - 2, text=self.theme["icon"], anchor="w", font=self.font(20, emoji=True))
        c.create_text(20 + 44 * self.scale(), HUD_H / 2 - 2, text=self.theme["name"], anchor="w", fill="white",
                      font=self.font(20, title=True))
        self.draw_top_right()

    def draw_pill(self, x, y, text, anchor="center", size=13, fg="white", bg=None):
        """Klein label met afgeronde achtergrond (score, tijd, ...)."""
        fnt = self.font(size)
        tw = text_width(text, fnt)
        hgt = 32 * self.scale()
        pw = tw + 28
        if anchor == "w":
            x1 = x
        elif anchor == "e":
            x1 = x - pw
        else:
            x1 = x - pw / 2
        self.rrect(x1, y - hgt / 2, x1 + pw, y + hgt / 2, hgt / 2, fill=bg or darken(self.bg[0], 0.35),
                   outline=lighten(self.accent, 0.3), width=2)
        self.canvas.create_text(x1 + pw / 2, y, text=text, fill=fg, font=fnt)

    def draw_flash(self, now):
        if now >= self.flash_until or self.phase != "play":
            return
        w = self.get_width()
        fy = self.field_bottom() - 46
        fnt = self.font(15)
        pw = text_width(self.flash_msg, fnt) + 60
        self.rrect(w / 2 - pw / 2, fy - 24, w / 2 + pw / 2, fy + 24, 24, fill="white", outline=self.accent, width=3)
        self.canvas.create_text(w / 2, fy, text=self.flash_msg, fill=DARK, font=fnt)

    # ----- uitleg / pauze -----
    def draw_howto(self, now, intro=True):
        """Kaart met het doel van het spel en welke knop wat doet."""
        c = self.canvas
        w = self.get_width()
        top, bottom = HUD_H + 10, self.field_bottom() - 10
        groups = self.player_controls()
        ncol = max(1, len(groups))
        nrows = max([len(g[2]) for g in groups] or [0])
        titled = any(g[0] for g in groups)

        def needed(k):
            return (66 + 62 + 30 + (36 if titled else 0) + nrows * 46 + 44 + 34 + 80 + 24) * k

        k = self.scale()
        if needed(k) > bottom - top:
            k *= (bottom - top) / needed(k)
        pw = min(w - 40, (560 if ncol == 1 else 820) * k)
        ph = needed(k)
        cx = w / 2
        y1 = (top + bottom) / 2 - ph / 2
        x1 = cx - pw / 2
        self.dim()
        self.draw_panel(x1, y1, x1 + pw, y1 + ph)

        def fnt(sz, bold=True, title=False):
            return (FONT_TITLE if title else FONT, -max(8, int(sz * k)), "bold" if bold else "normal")

        y = y1 + 40 * k
        head = f"{self.theme['icon']}  {self.theme['name']}" if intro else "⏸  Pauze"
        c.create_text(cx, y, text=head, fill=self.accent, font=fnt(30, title=True))
        y += 34 * k
        goal = self.GOAL if intro else "Het spel staat even stil. Klaar? Druk op A om verder te spelen."
        c.create_text(cx, y, text=goal, anchor="n", fill=DARK, font=fnt(17, bold=False),
                      width=pw - 70 * k, justify="center")
        y += 62 * k
        c.create_text(cx, y, text="ZO BESTUUR JE HET SPEL", fill=MUTED, font=fnt(13))
        c.create_line(x1 + 40 * k, y + 16 * k, x1 + pw - 40 * k, y + 16 * k, fill="#e5e7eb", width=2)
        y += 30 * k

        chip = 34 * k
        col_w = (pw - 60 * k) / ncol
        for gi, (title, color, rows) in enumerate(groups):
            gx = x1 + 30 * k + gi * col_w + 12 * k
            gy = y
            if titled:
                if title:
                    tf = fnt(16)
                    tw = text_width(title, tf)
                    self.rrect(gx, gy + 4 * k, gx + tw + 28 * k, gy + 32 * k, 14 * k,
                               fill=color or DARK, outline="")
                    c.create_text(gx + 14 * k, gy + 18 * k, text=title, anchor="w",
                                  fill=DARK if color and sum(hex_rgb(color)) > 450 else "white", font=tf)
                gy += 36 * k
            for keys, text in rows:
                cyr = gy + 22 * k
                xe = self.draw_chips(gx, cyr, keys, chip)
                c.create_text(xe + 12 * k, cyr, text=text, anchor="w", fill=DARK, font=fnt(17),
                              width=max(60, col_w - (xe - gx) - 30 * k))
                gy += 46 * k
        y += (36 * k if titled else 0) + nrows * 46 * k + 8 * k

        # Pauze-knop (Start) voor iedereen
        pf = fnt(16)
        sw = self.chip_width("START", chip)
        tw = text_width("Pauze", pf)
        sx = cx - (sw + 10 * k + tw) / 2
        self.draw_chip(sx, y + 14 * k, "START", chip)
        c.create_text(sx + sw + 10 * k, y + 14 * k, text="Pauze", anchor="w", fill=DARK, font=pf)
        y += 44 * k

        c.create_text(cx, y, text=KEYBOARD_HINT, fill=MUTED, font=fnt(12, bold=False),
                      width=pw - 60 * k, justify="center")
        y += 34 * k

        bh, bw = 52 * k, min(250 * k, (pw - 80 * k) / 2)
        by = y + 6 * k
        if intro:
            self.draw_button(cx - bw - 10, by, cx - 10, by + bh, "▶ Start!", "#22c55e", self.begin_play,
                             size=15 * k / self.scale(), chip="BTN_A")
            self.draw_button(cx + 10, by, cx + bw + 10, by + bh, "🏠 Menu", "#ff9f1c", self.go_menu,
                             size=15 * k / self.scale(), chip="SELECT")
        else:
            self.draw_button(cx - bw - 10, by, cx - 10, by + bh, "▶ Verder", "#22c55e", self.resume,
                             size=15 * k / self.scale(), chip="BTN_A")
            self.draw_button(cx + 10, by, cx + bw + 10, by + bh, "🏠 Menu", "#ff9f1c", self.go_menu,
                             size=15 * k / self.scale(), chip="BTN_B")

    # ----- aftellen -----
    def draw_countdown(self, now):
        c = self.canvas
        w = self.get_width()
        cy = (HUD_H + self.field_bottom()) / 2
        left = self.countdown_end - now
        n = max(1, math.ceil(left))
        frac = n - left                      # 0 -> 1 binnen elke seconde
        s = self.scale()
        r = (70 + 25 * (1 - frac)) * s
        c.create_oval(w / 2 - r, cy - r, w / 2 + r, cy + r, fill=self.accent, outline="white", width=6)
        c.create_text(w / 2, cy, text=str(n), fill="white", font=self.font(64, title=True))
        c.create_text(w / 2, cy + r + 30 * s, text="Maak je klaar…", fill="white", font=self.font(18))

    def draw_go(self, now):
        w = self.get_width()
        cy = (HUD_H + self.field_bottom()) / 2
        t = 1 - (self.go_until - now) / 0.8
        size = int(60 + 40 * t)
        self.canvas.create_text(w / 2 + 4, cy + 5, text="GO!", fill=darken(self.bg[0], 0.4),
                                font=(FONT_TITLE, size, "bold"))
        self.canvas.create_text(w / 2, cy, text="GO!", fill="#facc15", font=(FONT_TITLE, size, "bold"))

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
        self.particles = [p for p in self.particles if p[5] > 0][-400:]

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
    def draw_end(self, now):
        """Eindscherm met sterren-beloning en knoppen."""
        c = self.canvas
        s = self.scale()
        w = self.get_width()
        top, bottom = HUD_H + 10, self.field_bottom() - 10
        pw, ph = min(w - 40, 560 * s), min(bottom - top, 350 * s)
        cx, cy = w / 2, (top + bottom) / 2
        x1, y1 = cx - pw / 2, cy - ph / 2
        self.dim()
        self.draw_panel(x1, y1, x1 + pw, y1 + ph, 30)
        bounce = math.sin(now * 4) * 4
        c.create_text(cx, y1 + ph * 0.16 + bounce, text=self.end_title, fill=self.accent,
                      font=self.font(25, title=True), width=pw - 30, justify="center")
        stars = "".join("⭐" if i < self.end_stars else "☆" for i in range(3))
        c.create_text(cx, y1 + ph * 0.37, text=stars, font=self.font(30, emoji=True), fill="#f59e0b")
        c.create_text(cx, y1 + ph * 0.55, text=self.end_sub, fill=DARK, font=self.font(14, bold=False),
                      width=pw - 40, justify="center")
        if self.end_extra:
            c.create_text(cx, y1 + ph * 0.67, text=self.end_extra, fill="#b45309", font=self.font(14))
        bw, bh, by = min(200 * s, pw / 2 - 30), 52 * s, y1 + ph * 0.76
        self.draw_button(cx - bw - 10, by, cx - 10, by + bh, "🔁 Opnieuw", "#14b8a6", self.restart_game,
                         size=14, chip="BTN_A")
        self.draw_button(cx + 10, by, cx + bw + 10, by + bh, "🏠 Menu", "#ff9f1c", self.go_menu,
                         size=14, chip="BTN_B")

    def destroy(self):
        try:
            self.container.destroy()
        except Exception:
            pass


# ---------------- Hoofdmenu ----------------
class MainMenu(BaseGame):
    """Hoofdmenu met 4 grote spelkaarten."""
    THEME = 0

    def __init__(self, root, app):
        super().__init__(root, app)
        self.phase = "menu"
        self.selected = 0          # 0..3 -> spel 1..4
        self.player_choice = getattr(app, "last_players", 1)
        self.hover = [0.0] * 4     # animatie voor hover/selectie
        self.tick()

    def mouse_active(self):
        return True

    def on_escape(self):
        pass                       # in het menu doet Esc niets (afsluiten gaat via de Stop-knop)

    def layout(self):
        w, h = self.get_width(), self.get_height()
        gap = int(18 * self.scale())
        top, bottom = h * 0.36, h - LEGEND_H - 16
        ch = (bottom - top - gap) / 2
        cw = min((w - 3 * gap) / 2, 480)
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
        self.app.last_players = self.player_choice
        self.app.start_game(self.selected + 1, self.player_choice)

    def set_players(self, n):
        self.player_choice = n

    def rainbow_title(self, cx, y, text, size, now):
        """Elke letter een eigen kleur en een zachte wiebel."""
        sz = max(8, int(size * self.scale()))
        fnt = (FONT_TITLE, sz, "bold")
        widths = [text_width(ch, fnt) for ch in text]
        x = cx - sum(widths) / 2
        for i, ch in enumerate(text):
            yy = y + math.sin(now * 3 + i * 0.6) * 4
            self.canvas.create_text(x + 3, yy + 4, text=ch, anchor="w", fill=darken(self.bg[0], 0.4), font=fnt)
            self.canvas.create_text(x, yy, text=ch, anchor="w", fill=RAINBOW[i % len(RAINBOW)], font=fnt)
            x += widths[i]

    def tick(self):
        if not self._screen_alive():
            return
        now = time.time()
        self.state = self._current_state()

        if self.pressed("OMHOOG", "OMLAAG"):
            self.selected = (self.selected + 2) % 4
            Sound.play("pop")
        if self.pressed("LINKS", "RECHTS"):
            self.selected = (self.selected // 2) * 2 + ((self.selected % 2) + 1) % 2
            Sound.play("pop")
        if self.pressed("BTN_X", "SELECT"):
            self.player_choice = 2 if self.player_choice == 1 else 1
            Sound.play("click")
        if self.pressed("BTN_A", "START"):
            Sound.play("click")
            self.start_selected()
            return

        for i in range(4):
            target = 1.0 if i == self.selected else 0.0
            self.hover[i] += (target - self.hover[i]) * 0.25

        self.update_status()
        self.draw(now)
        self.prev_state = dict(self.state)
        self.root.after(FRAME_MS, self.tick)

    def record_text(self, game):
        rec = self.app.records
        if game == 1 and rec.get("sterrenjacht_tijd") is not None:
            return f"🏆 Record: {fmt_sec(rec.get('sterrenjacht_tijd'))} s"
        if game == 4 and rec.get("space_score") is not None:
            return f"🏆 Record: {rec.get('space_score')} punten"
        return ""

    def draw(self, now):
        c = self.canvas
        w, h = self.get_width(), self.get_height()
        s = self.scale()
        self.begin_frame(now)
        self.draw_button(14, 14, 130, HUD_H - 16, "✖ Stop", "#e11d48", self.app.quit, size=12)
        self.draw_top_right(in_game=False)

        self.rainbow_title(w / 2, h * 0.11, "MEGA ARCADE", 44, now)
        c.create_text(w / 2, h * 0.19, text="Kies een spel en speel mee!", fill="white", font=self.font(16))

        # Aantal spelers
        pw, ph, py = 175 * s, 44 * s, h * 0.235
        for n, label, xs in ((1, "👤 1 speler", w / 2 - pw - 8), (2, "👥 2 spelers", w / 2 + 8)):
            sel = self.player_choice == n
            self.draw_button(xs, py, xs + pw, py + ph, label, "#facc15" if sel else "#6d3fa3",
                             lambda n=n: self.set_players(n), size=14, fg=DARK if sel else "white")

        # Spelkaarten
        for i, (x1, y1, x2, y2) in enumerate(self.layout()):
            g = GAMES[i + 1]
            hv = self.hover[i]
            grow = 6 * hv
            x1, y1, x2, y2 = x1 - grow, y1 - grow, x2 + grow, y2 + grow
            self.rrect(x1 + 5, y1 + 8, x2 + 5, y2 + 8, 26, fill=darken(g["color"], 0.55))
            self.rrect(x1, y1, x2, y2, 26, fill=lerp_color(g["color"], "#ffffff", 0.12 * hv),
                       outline="white" if hv > 0.5 else lighten(g["color"], 0.4), width=5 if hv > 0.5 else 2)
            ch = y2 - y1
            bob = math.sin(now * 5) * 4 * hv
            d = min(ch * 0.7, (x2 - x1) * 0.3)
            ix1, iy1 = x1 + 14, (y1 + y2) / 2 - d / 2
            c.create_oval(ix1, iy1, ix1 + d, iy1 + d, fill=lighten(g["color"], 0.4), outline="")
            c.create_text(ix1 + d / 2, (y1 + y2) / 2 + bob, text=g["icon"],
                          font=(EMOJI, max(8, int(d * 0.36)), "normal"))
            tx = ix1 + d + 16
            tw = x2 - tx - 12
            c.create_text(tx, y1 + ch * 0.27, text=g["name"], anchor="w", fill="white", font=self.font(19, title=True),
                          width=tw)
            c.create_text(tx, y1 + ch * 0.50, text=g["desc"], anchor="w", fill=lighten(g["color"], 0.85),
                          font=self.font(13, bold=False), width=tw)
            info = ("👥 " if "2" in g["players"] else "👤 ") + g["players"]
            rec = self.record_text(i + 1)
            c.create_text(tx, y1 + ch * 0.73, text=info + ("   " + rec if rec else ""), anchor="w",
                          fill=lighten(g["color"], 0.7), font=self.font(11), width=tw)
            self.buttons.append((x1, y1, x2, y2, self.start_selected_i(i)))

        self.draw_legend([("item", ["DPAD"], "Spel kiezen"),
                          ("item", ["BTN_A", "START"], "Spelen"),
                          ("sep",),
                          ("item", ["BTN_X", "SELECT"], "1 of 2 spelers"),
                          ("sep",),
                          ("item", ["MOUSE"], "Of klik op een spel")])

    def start_selected_i(self, i):
        def go():
            self.selected = i
            self.start_selected()
        return go


# ---------------- Spel 1: Sterrenjacht ----------------
class StarCatchGame(BaseGame):
    """Vang 10 sterren met je raket, zo snel als je kan!"""
    THEME = 1
    TARGET = 10
    CATCH_R = 60
    GOAL = "Vlieg met je raket naar de ster en druk op A om hem te vangen. Vang er 10, zo snel als je kan!"

    def __init__(self, root, app, players=1):
        super().__init__(root, app, players)
        self.start()

    def player_controls(self):
        return [(None, None, [(["DPAD"], "Vliegen"),
                              (["BTN_A"], "Ster vangen"),
                              (["BTN_B"], "Turbo ⚡"),
                              (["BTN_X"], "Terug naar het midden"),
                              (["MOUSE"], "Of: sleep de raket en klik op de ster")])]

    def field_top(self):
        return HUD_H + 50

    def reset(self):
        self.score = 0
        self.elapsed = 0.0
        self.px, self.py = self.get_width() / 2, (self.field_top() + self.field_bottom()) / 2
        self.goal = self._new_goal()
        self.boost_until = 0.0

    def _new_goal(self):
        w = self.get_width()
        m = 60
        for _ in range(20):        # niet té dicht bij de raket
            g = (random.uniform(m, w - m), random.uniform(self.field_top() + m, self.field_bottom() - m))
            if math.hypot(g[0] - self.px, g[1] - self.py) > 180:
                return g
        return g

    def _move_to(self, e):
        w = self.get_width()
        self.px = max(25, min(w - 25, e.x))
        self.py = max(self.field_top() + 25, min(self.field_bottom() - 25, e.y))

    def on_drag(self, e):
        self._move_to(e)

    def on_click(self, e):
        self._move_to(e)
        self.try_catch()

    def near_goal(self):
        return math.hypot(self.px - self.goal[0], self.py - self.goal[1]) < self.CATCH_R

    def try_catch(self):
        if self.near_goal():
            self.score += 1
            self.burst(self.goal[0], self.goal[1], 28, ["#ffca3a", "#ff9f1c", "#ffffff"])
            Sound.play("good")
            if self.score >= self.TARGET:
                self.finish()
            else:
                self.flash(random.choice(["Super! ⭐", "Goed gedaan! 🎉", "Yes! Nog eentje erbij!"]), 1.0)
                self.goal = self._new_goal()
        else:
            Sound.play("bad")
            self.flash("Nog iets dichterbij vliegen! 💪", 1.0)

    def finish(self):
        t = self.elapsed
        stars = 3 if t <= 30 else 2 if t <= 50 else 1
        new = self.app.records.submit("sterrenjacht_tijd", round(t, 1), lower_is_better=True)
        extra = "🏆 Nieuw record!" if new else f"🏆 Record: {fmt_sec(self.app.records.get('sterrenjacht_tijd'))} s"
        self.end_game("Wauw, je bent een sterrenjager! 🌟",
                      f"Je ving alle {self.TARGET} sterren in {fmt_sec(t)} seconden!", stars, extra=extra)

    def update(self, dt, now):
        w = self.get_width()
        top, bottom = self.field_top(), self.field_bottom()
        self.elapsed += dt

        if self.pressed("BTN_A"):
            self.try_catch()
            if self.phase != "play":
                return
        if self.pressed("BTN_B"):
            self.boost_until = now + 3.0
            self.flash("TURBO! ⚡", 1.2)
        if self.pressed("BTN_X"):
            self.px, self.py = w / 2, (top + bottom) / 2
            self.flash("Terug naar het midden!", 1.0)

        dx = self.state["RECHTS"] - self.state["LINKS"]
        dy = self.state["OMLAAG"] - self.state["OMHOOG"]
        if dx and dy:
            dx *= 0.707
            dy *= 0.707
        speed = 380 * (2.2 if now < self.boost_until else 1.0) * self.scale()
        self.px = max(25, min(w - 25, self.px + dx * speed * dt))
        self.py = max(top + 25, min(bottom - 25, self.py + dy * speed * dt))
        if dx or dy:
            self.sparkle(self.px - 10, self.py + 12, random.choice(["#ffca3a", "#ff9f1c", "#ffffff"]))

        # Venster kleiner gemaakt? Dan de ster terug in beeld zetten.
        gx, gy = self.goal
        if gx > w - 30 or gy > bottom - 30 or gy < top + 30:
            self.goal = self._new_goal()

    def draw_game(self, now):
        c = self.canvas
        w = self.get_width()
        s = self.scale()

        # Voortgang: 10 sterretjes + tijd
        step = 32 * s
        sx0 = w / 2 - self.TARGET * step / 2
        for i in range(self.TARGET):
            c.create_text(sx0 + i * step + step / 2, HUD_H + 26, text="⭐" if i < self.score else "☆",
                          fill="#ffca3a", font=self.font(17, emoji=True))
        self.draw_pill(w - 16, HUD_H + 26, f"⏱ {fmt_sec(self.elapsed)} s", anchor="e", size=12)

        # De ster
        gx, gy = self.goal
        pulse = 28 + 6 * math.sin(now * 5)
        c.create_oval(gx - pulse - 10, gy - pulse - 10, gx + pulse + 10, gy + pulse + 10, fill="#8a6bff", outline="")
        c.create_oval(gx - pulse, gy - pulse, gx + pulse, gy + pulse, fill="#ffe08a", outline="white", width=3)
        c.create_text(gx, gy + math.sin(now * 4) * 3, text="⭐", font=self.font(26, emoji=True))

        # De raket
        boosting = now < self.boost_until
        r = 36 if boosting else 30
        c.create_oval(self.px - r, self.py - r, self.px + r, self.py + r,
                      fill="#ff7eb6" if boosting else "#4cc9f0", outline="white", width=2)
        c.create_text(self.px, self.py, text="🚀", font=self.font(26, emoji=True))

        # Dichtbij de ster? Laat zien welke knop je moet indrukken.
        if self.phase == "play" and self.near_goal():
            fnt = self.font(13)
            tw = text_width("Druk op", fnt)
            chip = 28 * s
            bw = tw + chip + 34
            # Ballon boven de raket, maar altijd helemaal in beeld
            by = self.py - 62 if self.py - 62 > self.field_top() else self.py + 62
            bx = max(bw / 2 + 6, min(w - bw / 2 - 6, self.px))
            self.rrect(bx - bw / 2, by - 20 * s, bx + bw / 2, by + 20 * s, 18 * s, fill="white",
                       outline="#22c55e", width=3)
            c.create_text(bx - bw / 2 + 14, by, text="Druk op", anchor="w", fill=DARK, font=fnt)
            self.draw_chip(bx - bw / 2 + 20 + tw, by, "BTN_A", chip)
        elif boosting:
            c.create_text(self.px, self.py - 52, text="⚡ TURBO!", fill="#ffe14d", font=self.font(13))


# ---------------- Spel 2: Pong ----------------
class PongGame(BaseGame):
    """Wie scoort als eerste 5 punten?"""
    THEME = 2
    WIN_POINTS = 5
    P1C, P2C, CPUC = "#ffca3a", "#ff7eb6", "#4cc9f0"

    def __init__(self, root, app, players=1):
        super().__init__(root, app, players)
        if players == 2:
            self.GOAL = ("Speler 1 speelt links (geel), speler 2 rechts (roze). "
                         "Sla de bal terug! Wie het eerst 5 punten heeft, wint.")
        else:
            self.GOAL = "Jij speelt links, de computer rechts. Sla de bal terug! Wie het eerst 5 punten heeft, wint."
        self.paddle_w = 16
        self.start()

    def player_controls(self):
        if self.players == 2:
            return [("Speler 1", self.P1C, [(["UPDOWN"], "Batje omhoog / omlaag"),
                                            (["MOUSE"], "Of: beweeg de muis")]),
                    ("Speler 2", self.P2C, [(["BTN_X"], "Batje omhoog"),
                                            (["BTN_Y"], "Batje omlaag")])]
        return [(None, None, [(["UPDOWN"], "Batje omhoog / omlaag"),
                              (["MOUSE"], "Of: beweeg de muis op en neer")])]

    def field_top(self):
        return HUD_H + 46

    def paddle_h(self):
        return max(80, (self.field_bottom() - self.field_top()) * 0.2)

    def reset(self):
        self.score1 = self.score2 = 0
        mid = (self.field_top() + self.field_bottom()) / 2
        self.p1_y = self.p2_y = mid
        self.trail = []
        self.reset_ball(random.choice((1, 2)))

    def on_motion(self, e):
        ph = self.paddle_h()
        self.p1_y = max(self.field_top() + ph / 2, min(self.field_bottom() - ph / 2, e.y))

    def reset_ball(self, scorer):
        self.ball_x, self.ball_y = self.get_width() / 2, (self.field_top() + self.field_bottom()) / 2
        self.ball_vx = 340 * (-1 if scorer == 1 else 1) * self.scale()
        self.ball_vy = random.uniform(-200, 200)
        self.serve_at = time.time() + 1.0          # even wachten zodat iedereen klaar is
        self.ai_error = random.uniform(-30, 30)
        self.trail = []

    def on_play_start(self, now):
        self.serve_at = now + 0.6

    def update(self, dt, now):
        w = self.get_width()
        top, bottom = self.field_top(), self.field_bottom()
        ph, pw = self.paddle_h(), self.paddle_w
        speed = 460 * self.scale()

        self.p1_y += (self.state["OMLAAG"] - self.state["OMHOOG"]) * speed * dt
        if self.players == 1:
            # Computer: volgt de bal als die eraan komt, anders terug naar het midden
            target = self.ball_y + self.ai_error if self.ball_vx > 0 else (top + bottom) / 2
            step = (290 if self.ball_vx > 0 else 150) * self.scale() * dt
            diff = target - self.p2_y
            if abs(diff) > 6:
                self.p2_y += max(-step, min(step, diff))
        else:
            self.p2_y += (self.state["BTN_Y"] - self.state["BTN_X"]) * speed * dt
        self.p1_y = max(top + ph / 2, min(bottom - ph / 2, self.p1_y))
        self.p2_y = max(top + ph / 2, min(bottom - ph / 2, self.p2_y))

        if now < self.serve_at:
            self.ball_x = w / 2
            return

        self.ball_x += self.ball_vx * dt
        self.ball_y += self.ball_vy * dt
        self.trail.append((self.ball_x, self.ball_y))
        self.trail = self.trail[-9:]

        # Vaste richting kiezen (abs) i.p.v. omdraaien, zodat de bal
        # nooit langs de rand kan blijven "trillen".
        if self.ball_y - 10 <= top:
            self.ball_y = top + 10
            self.ball_vy = abs(self.ball_vy)
        elif self.ball_y + 10 >= bottom:
            self.ball_y = bottom - 10
            self.ball_vy = -abs(self.ball_vy)

        max_v = 820 * self.scale()
        p1_x, p2_x = 45, w - 45
        if self.ball_vx < 0 and self.ball_x - 10 <= p1_x + pw / 2 and self.ball_x + 10 >= p1_x - pw / 2:
            if abs(self.ball_y - self.p1_y) <= ph / 2 + 10:
                self.ball_x = p1_x + pw / 2 + 10
                self.ball_vx = min(max_v, abs(self.ball_vx) * 1.06)
                self.ball_vy = (self.ball_y - self.p1_y) / (ph / 2) * 360
                Sound.play("pop")
                self.burst(self.ball_x, self.ball_y, 6, ["#ffffff", self.P1C])
        if self.ball_vx > 0 and self.ball_x + 10 >= p2_x - pw / 2 and self.ball_x - 10 <= p2_x + pw / 2:
            if abs(self.ball_y - self.p2_y) <= ph / 2 + 10:
                self.ball_x = p2_x - pw / 2 - 10
                self.ball_vx = -min(max_v, abs(self.ball_vx) * 1.06)
                self.ball_vy = (self.ball_y - self.p2_y) / (ph / 2) * 360
                self.ai_error = random.uniform(-30, 30)
                Sound.play("pop")
                self.burst(self.ball_x, self.ball_y, 6, ["#ffffff", self.P2C])

        if self.ball_x < 0:
            self.score2 += 1
            if self.score2 >= self.WIN_POINTS:
                if self.players == 1:
                    self.end_game("De computer wint! 🤖", f"Jij scoorde {self.score1} punten. Probeer het nog eens!",
                                  2 if self.score1 >= 3 else 1, win=False)
                else:
                    self.end_game("Speler 2 wint! 🎉", f"{self.score1} – {self.score2}. Geweldig gespeeld!", 3)
            else:
                Sound.play("bad")
                self.flash("Punt voor " + ("de computer" if self.players == 1 else "speler 2"), 1.0)
                self.reset_ball(2)
        elif self.ball_x > w:
            self.score1 += 1
            if self.score1 >= self.WIN_POINTS:
                title = "Jij wint! 🎉" if self.players == 1 else "Speler 1 wint! 🎉"
                self.end_game(title, f"{self.score1} – {self.score2}. Geweldig gespeeld!", 3)
            else:
                Sound.play("good")
                self.flash("Punt voor " + ("jou! 🎉" if self.players == 1 else "speler 1!"), 1.0)
                self.reset_ball(1)

    def draw_game(self, now):
        c = self.canvas
        w = self.get_width()
        top, bottom = self.field_top(), self.field_bottom()
        p2c = self.P2C if self.players == 2 else self.CPUC

        # Score: naam + 5 bolletjes per speler
        n1 = "Jij" if self.players == 1 else "Speler 1"
        n2 = "Computer" if self.players == 1 else "Speler 2"
        yy = HUD_H + 23
        lf = self.font(13)
        c.create_text(20, yy, text=n1, anchor="w", fill=self.P1C, font=lf)
        c.create_text(w - 20, yy, text=n2, anchor="e", fill=p2c, font=lf)
        o1 = 20 + text_width(n1, lf) + 22
        o2 = w - 20 - text_width(n2, lf) - 22
        for i in range(self.WIN_POINTS):
            for xx, sc, col in ((o1 + i * 26, self.score1, self.P1C), (o2 - i * 26, self.score2, p2c)):
                c.create_oval(xx - 9, yy - 9, xx + 9, yy + 9, fill=col if sc > i else "", outline="white", width=2)

        c.create_line(0, top, w, top, fill=lighten(self.bg[1], 0.4), width=2)
        for y in range(int(top) + 12, int(bottom), 30):
            c.create_line(w / 2, y, w / 2, y + 15, fill=lighten(self.bg[1], 0.5), width=4)

        # Batjes en bal met staartje
        pw, ph = self.paddle_w, self.paddle_h()
        self.rrect(45 - pw / 2, self.p1_y - ph / 2, 45 + pw / 2, self.p1_y + ph / 2, 8,
                   fill=self.P1C, outline="white", width=2)
        self.rrect(w - 45 - pw / 2, self.p2_y - ph / 2, w - 45 + pw / 2, self.p2_y + ph / 2, 8,
                   fill=p2c, outline="white", width=2)
        for i, (tx, ty) in enumerate(self.trail):
            r = 3 + i * 0.8
            c.create_oval(tx - r, ty - r, tx + r, ty + r, fill=lighten("#ffe14d", 0.3 - i * 0.03), outline="")
        waiting = self.phase == "play" and now < self.serve_at
        if not waiting or int(now * 6) % 2 == 0:       # knipperen vlak voor het opslaan
            c.create_oval(self.ball_x - 13, self.ball_y - 13, self.ball_x + 13, self.ball_y + 13,
                          fill="#ffe14d", outline="")
            c.create_oval(self.ball_x - 10, self.ball_y - 10, self.ball_x + 10, self.ball_y + 10,
                          fill="white", outline="#ff9f1c", width=2)


# ---------------- Spel 3: Vier op een Rij ----------------
class ConnectFourGame(BaseGame):
    """Maak als eerste vier op een rij!"""
    THEME = 3
    COUNTDOWN = False
    P1, P2 = "#ffd23f", "#ef476f"

    def __init__(self, root, app, players=1):
        super().__init__(root, app, players)
        self.cols, self.rows = 7, 6
        if players == 2:
            self.GOAL = ("Jullie spelen om de beurt: speler 1 is geel, speler 2 is rood. "
                         "Wie als eerste 4 op een rij heeft (recht, schuin of omhoog), wint!")
        else:
            self.GOAL = "Jij bent geel, de computer is rood. Maak als eerste 4 op een rij: recht, schuin of omhoog!"
        self.start()

    def player_controls(self):
        title = "Om de beurt" if self.players == 2 else None
        return [(title, None, [(["LEFTRIGHT"], "Kolom kiezen"),
                               (["BTN_A"], "Steen laten vallen"),
                               (["MOUSE"], "Of: klik op een kolom")])]

    def reset(self):
        self.board = [[0] * self.rows for _ in range(self.cols)]
        self.turn = 1
        self.cursor_col = 3
        self.winning_coords = []
        self.anim = {}               # (kolom, rij) -> starttijd van de val-animatie
        self.ai_at = None

    def layout(self):
        w = self.get_width()
        cell = min((w - 40) / self.cols, (self.field_bottom() - HUD_H - 24) / 6.9, 92)
        x0 = (w - cell * self.cols) / 2
        y0 = HUD_H + cell * 0.95 + 6
        return cell, x0, y0

    def human_turn(self):
        return self.players == 2 or self.turn == 1

    def on_motion(self, e):
        if not self.human_turn():
            return
        cell, x0, _ = self.layout()
        if x0 <= e.x < x0 + cell * self.cols:
            self.cursor_col = int((e.x - x0) / cell)

    def on_click(self, e):
        if not self.human_turn():
            return
        cell, x0, y0 = self.layout()
        if x0 <= e.x < x0 + cell * self.cols and y0 - cell <= e.y <= y0 + cell * self.rows:
            self.cursor_col = int((e.x - x0) / cell)
            self.human_drop(time.time())

    def human_drop(self, now):
        if self.drop_stone(self.cursor_col, self.turn) and self.players == 1 and self.phase == "play":
            self.ai_at = now + 0.7

    def check_win(self):
        b = self.board
        for c in range(self.cols):
            for r in range(self.rows):
                p = b[c][r]
                if p == 0:
                    continue
                for dc, dr in ((1, 0), (0, 1), (1, 1), (1, -1)):
                    ce, re_ = c + 3 * dc, r + 3 * dr
                    if 0 <= ce < self.cols and 0 <= re_ < self.rows and \
                            all(b[c + i * dc][r + i * dr] == p for i in range(4)):
                        return p, [(c + i * dc, r + i * dr) for i in range(4)]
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
            self.flash("Deze kolom is vol! Kies een andere.", 1.2)
            return False
        self.board[col][r] = player
        self.anim[(col, r)] = time.time()
        Sound.play("pop")
        win, coords = self.check_win()
        if win:
            self.winning_coords = coords
            if self.players == 1 and win == 2:
                self.end_game("De computer wint! 🤖", "Goed geprobeerd! Probeer het nog eens!", 1, win=False)
            elif self.players == 1:
                self.end_game("Jij wint! 🎉", "Vier op een rij! Super!", 3)
            else:
                self.end_game(f"Speler {win} wint! 🎉", "Vier op een rij! Super!", 3)
        elif all(self.board[c][0] != 0 for c in range(self.cols)):
            self.end_game("Gelijkspel! 🤝", "Het bord is vol. Allebei goed gespeeld!", 2, win=False)
        else:
            self.turn = 2 if self.turn == 1 else 1
        return True

    def ai_move(self):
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
        # Liefst in het midden, dat speelt "slimmer" maar blijft te verslaan
        if valid:
            weights = [4 - abs(3 - c) for c in valid]
            self.drop_stone(random.choices(valid, weights)[0], 2)

    def update(self, dt, now):
        if self.players == 1 and self.turn == 2:
            if self.ai_at is not None and now >= self.ai_at:
                self.ai_at = None
                self.ai_move()
            return
        p2 = self.players == 2 and self.turn == 2
        if self.pressed("LINKS") or (p2 and self.pressed("BTN_X")):
            self.cursor_col = (self.cursor_col - 1) % self.cols
            Sound.play("click")
        if self.pressed("RECHTS") or (p2 and self.pressed("BTN_Y")):
            self.cursor_col = (self.cursor_col + 1) % self.cols
            Sound.play("click")
        if self.pressed("BTN_A"):
            self.human_drop(now)

    def draw_game(self, now):
        c = self.canvas
        w = self.get_width()
        cell, x0, y0 = self.layout()

        # Wie is er aan de beurt?
        if self.phase != "ended":
            if self.players == 1:
                who = "Jij bent" if self.turn == 1 else "Computer is"
            else:
                who = f"Speler {self.turn} is"
            col = self.P1 if self.turn == 1 else self.P2
            fnt = self.font(13)
            bw = text_width(who + " aan de beurt", fnt) + 60
            self.rrect(16, HUD_H + 12, 16 + bw, HUD_H + 50, 19, fill="white", outline=col, width=4)
            c.create_oval(28, HUD_H + 21, 48, HUD_H + 41, fill=col, outline=darken(col, 0.3))
            c.create_text(58, HUD_H + 31, text=who + " aan de beurt", anchor="w", fill=DARK, font=fnt)
            if self.human_turn():
                cx = x0 + self.cursor_col * cell + cell / 2
                cy = y0 - cell * 0.45 + math.sin(now * 6) * 5
                rr = cell * 0.36
                c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=col, outline="white", width=3)
                # Lichte "schaduw" in de kolom waar de steen zal landen
                lr = self.landing_row(self.cursor_col)
                if lr is not None:
                    self._ghost = (self.cursor_col, lr, col)
                else:
                    self._ghost = None
            else:
                self._ghost = None
                c.create_text(w / 2, y0 - cell * 0.45, text="De computer denkt na… 🤔", fill="white",
                              font=self.font(14))
        else:
            self._ghost = None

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
                if self._ghost and self._ghost[:2] == (col, row):
                    c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill="", outline=self._ghost[2],
                                  width=3, dash=(6, 4))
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
                c.create_oval(cx - r2 * 0.6, cy - r2 * 0.6, cx + r2 * 0.1, cy + r2 * 0.1,
                              fill=lighten(color, 0.35), outline="")


# ---------------- Spel 4: Space Invaders ----------------
class SpaceInvadersGame(BaseGame):
    """Schiet golf na golf aliens weg voordat ze landen!"""
    THEME = 4
    ROW_COLORS = ["#ff6b6b", "#ffd23f", "#6bff95", "#6bd4ff"]
    COLS, ROWS = 8, 4
    MAX_BULLETS = 4
    GOAL = ("Beweeg je raket en schiet de aliens weg voordat ze landen. "
            "Na elke golf komt er een nieuwe, een beetje sneller. Hoeveel golven haal jij?")

    def __init__(self, root, app, players=1):
        super().__init__(root, app, players)
        self.start()

    def player_controls(self):
        return [(None, None, [(["LEFTRIGHT"], "Bewegen"),
                              (["BTN_A"], "Schieten (vasthouden = snelvuur)"),
                              (["MOUSE"], "Of: klik om te schieten")])]

    def ship_y(self):
        return self.field_bottom() - 36

    def reset(self):
        self.score = 0
        self.wave = 1
        self.bullets = []
        self.next_shot = 0.0
        self.next_wave_at = None
        self.ship_x = self.get_width() / 2
        self.spawn_wave()

    def spawn_wave(self):
        w = self.get_width()
        sx = min(72, (w - 200) / (self.COLS - 1))
        x0 = w / 2 - sx * (self.COLS - 1) / 2
        self.aliens = [{"x": x0 + c * sx, "y": HUD_H + 74 + r * 44, "alive": True, "row": r}
                       for r in range(self.ROWS) for c in range(self.COLS)]
        self.alien_dir = 1
        self.base_speed = 30 + (self.wave - 1) * 12

    def shoot(self, now):
        if len(self.bullets) < self.MAX_BULLETS and self.next_wave_at is None:
            self.bullets.append([self.ship_x, self.ship_y() - 20])
            self.next_shot = now + 0.28
            Sound.play("pop")

    def on_click(self, e):
        self.shoot(time.time())

    def finish(self):
        cleared = self.wave - 1
        new = self.score > 0 and self.app.records.submit("space_score", self.score)
        best = self.app.records.get("space_score")
        extra = "🏆 Nieuw record!" if new else (f"🏆 Record: {best} punten" if best else "")
        title = "Super gedaan! 🦸" if cleared else "Oei! De aliens zijn geland 👾"
        golf = "golf" if cleared == 1 else "golven"
        sub = (f"Je versloeg {cleared} {golf} en scoorde {self.score} punten!" if cleared
               else f"Je scoorde {self.score} punten. Probeer het nog eens!")
        self.end_game(title, sub, max(1, min(3, cleared)), win=cleared >= 1, extra=extra)

    def update(self, dt, now):
        w = self.get_width()
        sy = self.ship_y()
        self.ship_x += (self.state["RECHTS"] - self.state["LINKS"]) * 400 * self.scale() * dt
        self.ship_x = max(30, min(w - 30, self.ship_x))
        if self.state["BTN_A"] and now >= self.next_shot:
            self.shoot(now)

        for b in self.bullets[:]:
            b[1] -= 540 * dt
            if b[1] < HUD_H:
                self.bullets.remove(b)

        if self.next_wave_at is not None:          # pauze tussen twee golven
            if now >= self.next_wave_at:
                self.next_wave_at = None
                self.spawn_wave()
            return

        alive = [a for a in self.aliens if a["alive"]]
        speed = self.base_speed * (1 + 1.5 * (1 - len(alive) / len(self.aliens)))
        edge_hit = False
        for a in alive:
            a["x"] += self.alien_dir * speed * dt
            # Alleen de rand in de looprichting telt, anders draaien ze
            # elk frame opnieuw om (en zakken ze veel te snel).
            if (self.alien_dir > 0 and a["x"] > w - 40) or (self.alien_dir < 0 and a["x"] < 40):
                edge_hit = True
        if edge_hit:
            self.alien_dir *= -1
            for a in alive:
                a["y"] += 14
        if any(a["y"] >= sy - 32 for a in alive):
            self.finish()
            return

        for b in self.bullets[:]:
            for a in alive:
                if a["alive"] and abs(b[0] - a["x"]) < 22 and abs(b[1] - a["y"]) < 18:
                    a["alive"] = False
                    self.score += 100
                    self.burst(a["x"], a["y"], 16, [self.ROW_COLORS[a["row"]], "#ffffff", "#ffca3a"])
                    Sound.play("good")
                    self.bullets.remove(b)
                    break

        if all(not a["alive"] for a in self.aliens):
            self.wave += 1
            self.score += 500
            self.next_wave_at = now + 2.2
            self.bullets = []
            self.burst(w / 2, (HUD_H + sy) / 2, 50)
            Sound.play("win")
            self.flash(f"Golf verslagen! +500  ·  Golf {self.wave} komt eraan 🚀", 2.2)

    def draw_game(self, now):
        c = self.canvas
        w = self.get_width()
        sy = self.ship_y()
        s = self.scale()

        # Golf, score en voortgangsbalk
        total = len(self.aliens)
        dead = sum(1 for a in self.aliens if not a["alive"])
        bx1, bx2, by = w / 2 - 130 * s, w / 2 + 130 * s, HUD_H + 26
        self.rrect(bx1, by - 9, bx2, by + 9, 9, fill="#1b2160", outline="white", width=2)
        if dead:
            self.rrect(bx1, by - 9, bx1 + (bx2 - bx1) * dead / total, by + 9, 9, fill="#6bff95")
        self.draw_pill(16, by, f"Golf {self.wave}", anchor="w", size=12)
        self.draw_pill(w - 16, by, f"⭐ {self.score}", anchor="e", size=12)

        # Schip
        c.create_oval(self.ship_x - 26, sy - 22, self.ship_x + 26, sy + 22, fill="#4cc9f0", outline="white", width=2)
        c.create_text(self.ship_x, sy, text="🚀", font=self.font(22, emoji=True))

        # Kogels
        for bx_, by_ in self.bullets:
            c.create_oval(bx_ - 7, by_ - 10, bx_ + 7, by_ + 10, fill="#ffe14d", outline="")
            c.create_oval(bx_ - 3, by_ - 7, bx_ + 3, by_ + 7, fill="white", outline="")

        # Aliens (wiebelen zachtjes)
        for a in self.aliens:
            if a["alive"]:
                y = a["y"] + math.sin(now * 4 + a["x"] * 0.05) * 3
                c.create_oval(a["x"] - 22, y - 18, a["x"] + 22, y + 18, fill=self.ROW_COLORS[a["row"]],
                              outline="white", width=2)
                c.create_text(a["x"], y, text="👾", font=self.font(15, emoji=True))

        # Landingslijn: hier mogen de aliens niet komen
        c.create_line(0, sy - 32 + 18, w, sy - 32 + 18, fill="#ff6b6b", dash=(8, 6), width=2)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
