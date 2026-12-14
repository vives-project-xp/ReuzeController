# =================================================================
# MEGA CONTROLLER - MULTI-GAMES MENU SYSTEEM
#
# Bevat: Hoofdmenu, Inputtest, Pong en Vier op een Rij (Connect Four).
# Werkt met Arduino via serieel protocol (115200 baud, "S d l u r b a y x").
# =================================================================

import sys
import time
import random
import threading
import tkinter as tk
from tkinter import ttk
import py_compile

# --- Sensor volgorde: EXACT hetzelfde als in de sketch (D2..D9) ---
SENSOR_NAMES = ["OMLAAG", "LINKS", "OMHOOG", "RECHTS", "BTN_B", "BTN_A", "BTN_Y", "BTN_X"]

W, H = 800, 560          # Canvasgrootte
HUD_H = 72               # Hoogte van de HUD-balk
BAUD = 115200


def detect_default_port():
    """Zoek de best passende COM-poort (bij voorkeur Arduino Nano 33)."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    ports = list_ports.comports()
    for p in ports:
        if p.vid == 0x2341:  # Officiële Arduino Nano 33 (BLE)
            return p.device
    if ports:
        return ports[0].device
    return None


class SerialReader:
    """Leest sensorstatus in een achtergrondthread vanaf de Arduino."""

    def __init__(self, port):
        import serial
        self.port = port
        self.state = {n: 0 for n in SENSOR_NAMES}
        self.last_rx = 0.0
        self.connected = True
        self._ser = serial.Serial(port, BAUD, timeout=0.5)
        self._stop = False
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()

    def _reader(self):
        while not self._stop:
            try:
                raw = self._ser.readline()
            except Exception:
                self.connected = False
                return
            if not raw:
                continue
            line = raw.decode("utf-8", "replace").strip()
            parts = line.split()
            if line.startswith("S") and len(parts) == 9:
                bits = parts[1:]
                if all(b in ("0", "1") for b in bits):
                    for name, b in zip(SENSOR_NAMES, bits):
                        self.state[name] = 1 if b == "1" else 0
                    self.last_rx = time.time()

    @property
    def alive(self):
        return self.connected and (time.time() - self.last_rx) < 0.5

    def close(self):
        self._stop = True
        try:
            self._ser.close()
        except Exception:
            pass


class App:
    """Hoofdapplicatie die beheert welk scherm (menu of spel) actief is."""

    def __init__(self, root):
        self.root = root
        self.root.title("Mega Controller - Multi-Games Menu")
        self.demo = False
        self.port = detect_default_port()
        self.reader = None
        self.current_screen = None
        if self.port:
            # Maak direct een verbinding zodat het menu meteen
            # "VERBONDEN" toont en de sensorlampjes live meebewegen.
            self.set_reader(False, self.port)
        self.show_main_menu()

    def set_reader(self, demo, port):
        self.demo = demo
        if self.reader:
            self.reader.close()
            self.reader = None
        if not demo and port:
            try:
                self.reader = SerialReader(port)
            except Exception:
                self.reader = None

    def show_main_menu(self):
        if self.current_screen:
            self.current_screen.destroy()
        self.current_screen = MainMenu(self.root, self)

    def start_game(self, game_type, players, demo, port):
        self.set_reader(demo, port)
        if self.current_screen:
            self.current_screen.destroy()

        if game_type == 1:
            self.current_screen = InputTestGame(self.root, self, demo, port)
        elif game_type == 2:
            self.current_screen = PongGame(self.root, self, players, demo, port)
        elif game_type == 3:
            self.current_screen = ConnectFourGame(self.root, self, players, demo, port)


class BaseGame:
    """Gedeelde basisklasse voor menu en spellen (beheert HUD, toolbar, sensorlezer en demo-invoer)."""
    DEMO_KEYS = {
        "Up": "OMHOOG", "w": "OMHOOG", "W": "OMHOOG",
        "Down": "OMLAAG", "s": "OMLAAG", "S": "OMLAAG",
        "Left": "LINKS", "a": "LINKS", "A": "LINKS",
        "Right": "RECHTS", "d": "RECHTS", "D": "RECHTS",
        "1": "BTN_B", "2": "BTN_A", "3": "BTN_Y", "4": "BTN_X",
    }

    def __init__(self, root, app, demo, port=None):
        self.root = root
        self.app = app
        self.demo = demo
        self.reader = app.reader

        self.state = {n: 0 for n in SENSOR_NAMES}
        self.prev_state = {n: 0 for n in SENSOR_NAMES}
        self.demo_keys = set()
        self.last_tick = time.time()

        self.container = tk.Frame(root, bg="#101418")
        self.container.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(self.container, width=W, height=H, bg="#101418", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        # Toolbar onderaan
        self.toolbar = tk.Frame(self.container, bg="#1c2128")
        self.toolbar.pack(fill="x", side="bottom")

        self.cb_var = tk.StringVar()
        self.port_cb = ttk.Combobox(self.toolbar, textvariable=self.cb_var, width=10, state="readonly")
        self.port_cb.pack(side="left", padx=8, pady=4)
        self.refresh_ports()

        tk.Button(self.toolbar, text="Verbinden", command=self.reconnect, width=10).pack(side="left", padx=4, pady=4)
        tk.Label(self.toolbar, text="(kies poort, klik Verbinden) | ESC of Y = Hoofdmenu", bg="#1c2128", fg="#a0a8b4").pack(side="left", padx=8)

        root.bind("<KeyPress>", lambda e: self.on_key(e, True))
        root.bind("<KeyRelease>", lambda e: self.on_key(e, False))
        root.bind("<Escape>", lambda e: self.app.show_main_menu())
        root.bind("y", lambda e: self.app.show_main_menu())
        root.bind("Y", lambda e: self.app.show_main_menu())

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
        self.app.set_reader(demo=False, port=port)
        self.reader = self.app.reader

    def on_key(self, event, pressed):
        # 'event.type' is platform-specifiek (int, differs per OS),
        # dus hier expliciet de state meegeven via de bindingen hierboven.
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
        if not self.demo and self.reader is not None:
            return self.reader.state
        return self._keyboard_state()

    def alive(self):
        if self.demo:
            return True
        return self.reader is not None and self.reader.alive

    def _screen_alive(self):
        """True als dit scherm nog bestaat (vermijdt crashes van
        een oude 'tick' die nog was ingepland na destroy)."""
        try:
            return self.container.winfo_exists()
        except Exception:
            return False

    def draw_hud(self, title_text=""):
        c = self.canvas
        c.create_rectangle(0, 0, W, HUD_H, fill="#1c2128", width=0)
        c.create_line(0, HUD_H, W, HUD_H, fill="#3a4150", width=2)

        c.create_text(16, 20, text=title_text, anchor="nw", fill="#ffffff", font=("Consolas", 14, "bold"))

        # 8 Sensorlampjes
        lamp_w, gap, x0, y0 = 68, 6, 210, 14
        for i, name in enumerate(SENSOR_NAMES):
            x = x0 + i * (lamp_w + gap)
            on = bool(self.state[name])
            color = "#38e05c" if on else "#3a4150"
            text_color = "#0a0d10" if on else "#7a8290"
            c.create_rectangle(x, y0, x + lamp_w, y0 + 30, fill=color, outline="")
            c.create_text(x + lamp_w / 2, y0 + 15, text=name, fill=text_color, font=("Consolas", 9, "bold"))

        # Verbindingsstatus
        if self.demo:
            status, color = "DEMO (toetsenbord)", "#ffd75e"
        elif self.reader is None or not self.reader.alive:
            status, color = "GEEN VERBINDING", "#ff5e5e"
        else:
            status, color = f"VERBONDEN ({self.reader.port})", "#38e05c"
        c.create_text(W - 16, HUD_H - 12, text=status, anchor="se", fill=color, font=("Consolas", 10, "bold"))

    def destroy(self):
        self.container.destroy()


class MainMenu(BaseGame):
    """Hoofdmenu bedienbaar via sensoren of toetsenbord."""

    def __init__(self, root, app):
        super().__init__(root, app, demo=app.demo)
        self.selected_row = 0
        self.demo_mode = app.demo
        self.game_choice = 1    # 1: Inputtest, 2: Pong, 3: Vier op een Rij
        self.player_choice = 1  # 1: 1 speler, 2: 2 spelers

        self.prev_nav_state = {n: 0 for n in SENSOR_NAMES}
        self.tick()

    def tick(self):
        # Sensoren én toetsenboard tegelijk gebruiken:
        # zo kun je het hoofdmenu altijd bedienen, met of zonder hardware.
        if not self._screen_alive():
            # Dit scherm is vervangen: stop de tick en wis alle
            # eventueel nog "ingehouden" toetsen zodat ze niet
            # doorleken naar het nieuwe scherm.
            self.demo_keys.clear()
            return
        raw = self._current_state()
        kb = self._keyboard_state()
        self.state = {n: (raw[n] or kb[n]) for n in SENSOR_NAMES}

        up = self.state["OMHOOG"] and not self.prev_nav_state["OMHOOG"]
        down = self.state["OMLAAG"] and not self.prev_nav_state["OMLAAG"]
        left = self.state["LINKS"] and not self.prev_nav_state["LINKS"]
        right = self.state["RECHTS"] and not self.prev_nav_state["RECHTS"]
        btn_a = self.state["BTN_A"] and not self.prev_nav_state["BTN_A"]
        btn_b = self.state["BTN_B"] and not self.prev_nav_state["BTN_B"]

        for k in self.state:
            self.prev_nav_state[k] = self.state[k]

        if up:
            self.selected_row = (self.selected_row - 1) % 5
        if down:
            self.selected_row = (self.selected_row + 1) % 5

        if left or right:
            if self.selected_row == 0:
                self.demo_mode = not self.demo_mode
                self.app.demo = self.demo_mode
            elif self.selected_row == 1:
                self.game_choice = 2 if self.game_choice == 1 else (3 if self.game_choice == 2 else 1)
            elif self.selected_row == 2:
                self.player_choice = 2 if self.player_choice == 1 else 1

        if btn_a:
            if self.selected_row == 3:
                self.app.start_game(self.game_choice, self.player_choice, self.demo_mode, self.app.port)
                return
            elif self.selected_row == 4:
                self.root.destroy()
                return
            else:
                if self.selected_row == 0:
                    self.demo_mode = not self.demo_mode
                    self.app.demo = self.demo_mode
                elif self.selected_row == 1:
                    self.game_choice = 2 if self.game_choice == 1 else (3 if self.game_choice == 2 else 1)
                elif self.selected_row == 2:
                    self.player_choice = 2 if self.player_choice == 1 else 1

        if btn_b:
            self.root.destroy()
            return

        self.draw_menu()
        self.root.after(40, self.tick)

    def draw_menu(self):
        c = self.canvas
        c.delete("all")
        self.draw_hud("MEGA CONTROLLER - HOOFDMENU")

        c.create_text(W / 2, 115, text="MULTIGAMES HOOFDMENU", fill="#4ea3ff", font=("Consolas", 22, "bold"), anchor="center")
        c.create_text(W / 2, 148, text="Navigeer met OMHOOG/OMLAAG, wijzig met LINKS/RECHTS, bevestig met A", fill="#a0a8b4", font=("Consolas", 10), anchor="center")

        rows = [
            ("Besturing / Modus", "DEMO (Toetsenbord)" if self.demo_mode else f"Hardware ({self.app.port or 'Geen poort'})"),
            ("Spel selectie", ["", "1. Inputtest", "2. Pong", "3. Vier op een Rij"][self.game_choice]),
            ("Aantal spelers", "1 Speler (tegen PC)" if self.player_choice == 1 else "2 Spelers"),
            ("▶ START SPEL", ""),
            ("▶ AFSLUITEN", "")
        ]

        y0 = 200
        for i, (label, val) in enumerate(rows):
            sel = (i == self.selected_row)
            bg_color = "#252d37" if sel else "#181d24"
            border_color = "#4ea3ff" if sel else "#3a4150"

            c.create_rectangle(150, y0 + i * 56, W - 150, y0 + i * 56 + 46, fill=bg_color, outline=border_color, width=2 if sel else 1)
            c.create_text(180, y0 + i * 56 + 23, text=label, fill="#ffffff" if sel else "#c0c8d4", font=("Consolas", 13, "bold"), anchor="w")
            if val:
                c.create_text(W - 180, y0 + i * 56 + 23, text=val, fill="#ffd75e" if sel else "#9098a4", font=("Consolas", 13, "bold"), anchor="e")

        c.create_text(W / 2, H - 45, text="Besturing menu: OMHOOG/OMLAAG (pijltjes/WASD) = Navigeren | LINKS/RECHTS (pijltjes/WASD) = Wijzigen | A (toets 2) = Bevestigen | B (toets 1) = Terug", fill="#7a8290", font=("Consolas", 9), anchor="center")


class InputTestGame(BaseGame):
    """Bestaande Inputtest spel binnen de nieuwe menu-structuur."""

    def __init__(self, root, app, demo, port):
        super().__init__(root, app, demo, port)
        self.score = 0
        self.px, self.py = W / 2, (H + HUD_H) / 2
        self.goal = self._new_goal()
        self.boost_until = 0.0
        self.flash_msg = ""
        self.flash_until = 0.0
        self.tick()

    def _new_goal(self):
        margin = 40
        return (random.uniform(margin, W - margin), random.uniform(HUD_H + margin, H - margin))

    def flash(self, msg, seconds):
        self.flash_msg = msg
        self.flash_until = time.time() + seconds

    def _button_pressed(self, name, now):
        if name == "BTN_A":
            dx = self.px - self.goal[0]
            dy = self.py - self.goal[1]
            if (dx * dx + dy * dy) ** 0.5 < 60:
                self.score += 1
                self.flash("GOAL! +1", 1.2)
                self.goal = self._new_goal()
            else:
                self.flash("Te ver weg - loop dichterbij en druk BTN_A!", 1.5)
        elif name == "BTN_B":
            self.boost_until = now + 2.0
            self.flash("BOOST 2s!", 1.2)
        elif name == "BTN_X":
            self.px, self.py = W / 2, (H + HUD_H) / 2
            self.flash("Terug naar het midden", 1.2)
        elif name == "BTN_Y":
            self.score = 0
            self.flash("Score gereset op 0", 1.2)

    def tick(self):
        if not self._screen_alive():
            self.demo_keys.clear()
            return
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now

        self.state = self._current_state()
        for name in ("BTN_B", "BTN_A", "BTN_Y", "BTN_X"):
            if self.state[name] == 1 and self.prev_state[name] == 0:
                self._button_pressed(name, now)
            self.prev_state[name] = self.state[name]

        if self.alive():
            dx = self.state["RECHTS"] - self.state["LINKS"]
            dy = self.state["OMLAAG"] - self.state["OMHOOG"]
            if dx and dy:
                dx *= 0.707
                dy *= 0.707
            speed = (280 * 2.5) if now < self.boost_until else 280
            self.px += dx * speed * dt
            self.py += dy * speed * dt
            self.px = max(12, min(W - 12, self.px))
            self.py = max(HUD_H + 12, min(H - 12, self.py))

        self._draw(now)
        self.root.after(33, self.tick)

    def _draw(self, now):
        c = self.canvas
        c.delete("all")
        self.draw_hud(f"INPUTTEST — SCORE: {self.score}")

        pulse = 14 + 4 * abs((now % 1) - 0.5)
        c.create_oval(self.goal[0] - pulse, self.goal[1] - pulse,
                      self.goal[0] + pulse, self.goal[1] + pulse,
                      fill="#ffd75e", outline="#fff2c0", width=2)
        c.create_text(self.goal[0], self.goal[1], text="A", fill="#5a4a00", font=("Consolas", 12, "bold"))

        boosting = now < self.boost_until
        color = "#ff9f2e" if boosting else "#4ea3ff"
        s = 24
        c.create_rectangle(self.px - s / 2, self.py - s / 2, self.px + s / 2, self.py + s / 2, fill=color, outline="#ffffff", width=2)
        if boosting:
            c.create_text(self.px, self.py - s / 2 - 10, text="BOOST!", fill=color, font=("Consolas", 11, "bold"))

        if now < self.flash_until:
            c.create_text(W / 2, H / 2 + 20, text=self.flash_msg, fill="#ffffff", font=("Consolas", 16, "bold"))

        c.create_text(W / 2, H - 14, text="Sensoren = Bewegen | B=Boost | A=Vang | X=Midden | Y=Reset | ESC/Y=Menu", fill="#7a8290", font=("Consolas", 10), anchor="center")


class PongGame(BaseGame):
    """Pong spel voor 1 of 2 spelers (Eerste naar 5 punten wint)."""

    def __init__(self, root, app, players, demo, port):
        super().__init__(root, app, demo, port)
        self.players = players
        self.score1 = 0
        self.score2 = 0

        self.paddle_h = 80
        self.paddle_w = 12
        self.p1_y = (H + HUD_H) / 2
        self.p2_y = (H + HUD_H) / 2

        self.ball_x = W / 2
        self.ball_y = (H + HUD_H) / 2
        self.ball_vx = 320 * (1 if random.random() > 0.5 else -1)
        self.ball_vy = random.uniform(-200, 200)
        self.winner = None
        self.tick()

    def reset_ball(self, scorer):
        self.ball_x = W / 2
        self.ball_y = (H + HUD_H) / 2
        self.ball_vx = 320 * (-1 if scorer == 1 else 1)
        self.ball_vy = random.uniform(-200, 200)

    def tick(self):
        if not self._screen_alive():
            self.demo_keys.clear()
            return
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now

        self.state = self._current_state()

        if not self.winner:
            # Speler 1 (Sensoren: OMHOOG / OMLAAG)
            dy1 = self.state["OMLAAG"] - self.state["OMHOOG"]
            self.p1_y += dy1 * 350 * dt
            self.p1_y = max(HUD_H + self.paddle_h / 2, min(H - self.paddle_h / 2, self.p1_y))

            # Speler 2
            if self.players == 1:
                # PC AI
                if self.ball_y < self.p2_y - 10:
                    self.p2_y -= 280 * dt
                elif self.ball_y > self.p2_y + 10:
                    self.p2_y += 280 * dt
            else:
                # 2 spelers: Speler 2 gebruikt BTN_X (omhoog) en BTN_Y (omlaag)
                dy2 = self.state["BTN_Y"] - self.state["BTN_X"]
                self.p2_y += dy2 * 350 * dt
            self.p2_y = max(HUD_H + self.paddle_h / 2, min(H - self.paddle_h / 2, self.p2_y))

            # Bal beweging
            self.ball_x += self.ball_vx * dt
            self.ball_y += self.ball_vy * dt

            if self.ball_y - 8 <= HUD_H:
                self.ball_y = HUD_H + 8
                self.ball_vy *= -1
            elif self.ball_y + 8 >= H:
                self.ball_y = H - 8
                self.ball_vy *= -1

            # Botsing P1 racket
            p1_x = 40
            if (self.ball_x - 8 <= p1_x + self.paddle_w / 2) and (p1_x - self.paddle_w / 2 <= self.ball_x + 8):
                if abs(self.ball_y - self.p1_y) <= self.paddle_h / 2 + 8:
                    self.ball_x = p1_x + self.paddle_w / 2 + 8
                    self.ball_vx *= -1.05
                    offset = (self.ball_y - self.p1_y) / (self.paddle_h / 2)
                    self.ball_vy = offset * 300

            # Botsing P2 racket
            p2_x = W - 40
            if (self.ball_x + 8 >= p2_x - self.paddle_w / 2) and (p2_x + self.paddle_w / 2 >= self.ball_x - 8):
                if abs(self.ball_y - self.p2_y) <= self.paddle_h / 2 + 8:
                    self.ball_x = p2_x - self.paddle_w / 2 - 8
                    self.ball_vx *= -1.05
                    offset = (self.ball_y - self.p2_y) / (self.paddle_h / 2)
                    self.ball_vy = offset * 300

            # Score check
            if self.ball_x < 0:
                self.score2 += 1
                if self.score2 >= 5:
                    self.winner = "Speler 2 (PC)" if self.players == 1 else "Speler 2"
                else:
                    self.reset_ball(2)
            elif self.ball_x > W:
                self.score1 += 1
                if self.score1 >= 5:
                    self.winner = "Speler 1"
                else:
                    self.reset_ball(1)

        self._draw()
        self.root.after(33, self.tick)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        self.draw_hud(f"PONG — Speler 1: {self.score1}  |  Speler 2: {self.score2}")

        for y in range(int(HUD_H) + 15, H, 30):
            c.create_line(W / 2, y, W / 2, y + 15, fill="#2a323d", width=2)

        c.create_rectangle(40 - self.paddle_w / 2, self.p1_y - self.paddle_h / 2,
                           40 + self.paddle_w / 2, self.p1_y + self.paddle_h / 2,
                           fill="#4ea3ff", outline="")

        c.create_rectangle(W - 40 - self.paddle_w / 2, self.p2_y - self.paddle_h / 2,
                           W - 40 + self.paddle_w / 2, self.p2_y + self.paddle_h / 2,
                           fill="#ff9f2e" if self.players == 2 else "#ff5e5e", outline="")

        c.create_oval(self.ball_x - 8, self.ball_y - 8, self.ball_x + 8, self.ball_y + 8, fill="#ffffff", outline="")

        if self.winner:
            c.create_rectangle(W / 2 - 200, H / 2 - 60, W / 2 + 200, H / 2 + 60, fill="#1c2128", outline="#ffd75e", width=2)
            c.create_text(W / 2, H / 2 - 15, text=f"GEWONNEN: {self.winner}!", fill="#ffd75e", font=("Consolas", 18, "bold"), anchor="center")
            c.create_text(W / 2, H / 2 + 20, text="Druk Y of ESC voor hoofdmenu", fill="#a0a8b4", font=("Consolas", 11), anchor="center")

        if self.players == 1:
            leg = "Speler 1: ↑↓ sensoren (of pijltjes/WASD) | PC speelt rechts | ESC = Hoofdmenu"
        else:
            leg = "Speler 1: ↑↓ sensoren | Speler 2: X (omhoog) / Y (omlaag) (of toets 4/3) | ESC = Hoofdmenu"
        c.create_text(W / 2, H - 14, text=leg, fill="#7a8290", font=("Consolas", 10), anchor="center")


class ConnectFourGame(BaseGame):
    """Vier op een Rij (Connect Four) voor 1 of 2 spelers."""

    def __init__(self, root, app, players, demo, port):
        super().__init__(root, app, demo, port)
        self.players = players
        self.cols = 7
        self.rows = 6
        self.board = [[0 for _ in range(self.rows)] for _ in range(self.cols)]
        self.turn = 1
        self.cursor_col = 3
        self.winner = None
        self.winning_coords = []

        self.prev_input = {n: 0 for n in SENSOR_NAMES}
        self.tick()

    def check_win(self):
        b = self.board
        for c in range(self.cols):
            for r in range(self.rows):
                p = b[c][r]
                if p == 0:
                    continue
                if c + 3 < self.cols and all(b[c+i][r] == p for i in range(4)):
                    return p, [(c+i, r) for i in range(4)]
                if r + 3 < self.rows and all(b[c][r+i] == p for i in range(4)):
                    return p, [(c, r+i) for i in range(4)]
                if c + 3 < self.cols and r + 3 < self.rows and all(b[c+i][r+i] == p for i in range(4)):
                    return p, [(c+i, r+i) for i in range(4)]
                if c + 3 < self.cols and r - 3 >= 0 and all(b[c+i][r-i] == p for i in range(4)):
                    return p, [(c+i, r-i) for i in range(4)]
        return 0, []

    def drop_stone(self, col, player):
        for r in range(self.rows - 1, -1, -1):
            if self.board[col][r] == 0:
                self.board[col][r] = player
                w, coords = self.check_win()
                if w:
                    self.winner = w
                    self.winning_coords = coords
                else:
                    self.turn = 2 if self.turn == 1 else 1
                return True
        return False

    def ai_move(self):
        # AI: win als kan, blokkeer als nodig, anders willekeurige zet
        for c in range(self.cols):
            if self.board[c][0] == 0:
                for r in range(self.rows - 1, -1, -1):
                    if self.board[c][r] == 0:
                        self.board[c][r] = 2
                        w, _ = self.check_win()
                        self.board[c][r] = 0
                        if w == 2:
                            self.drop_stone(c, 2)
                            return
                        break

        for c in range(self.cols):
            if self.board[c][0] == 0:
                for r in range(self.rows - 1, -1, -1):
                    if self.board[c][r] == 0:
                        self.board[c][r] = 1
                        w, _ = self.check_win()
                        self.board[c][r] = 0
                        if w == 1:
                            self.drop_stone(c, 2)
                            return
                        break

        valid_cols = [c for c in range(self.cols) if self.board[c][0] == 0]
        if valid_cols:
            self.drop_stone(random.choice(valid_cols), 2)

    def tick(self):
        if not self._screen_alive():
            self.demo_keys.clear()
            return
        self.state = self._current_state()

        left = self.state["LINKS"] and not self.prev_input["LINKS"]
        right = self.state["RECHTS"] and not self.prev_input["RECHTS"]
        btn_a = self.state["BTN_A"] and not self.prev_input["BTN_A"]
        btn_b = self.state["BTN_B"] and not self.prev_input["BTN_B"]
        btn_x = self.state["BTN_X"] and not self.prev_input["BTN_X"]
        btn_y = self.state["BTN_Y"] and not self.prev_input["BTN_Y"]

        for k in self.state:
            self.prev_input[k] = self.state[k]

        if not self.winner:
            if self.turn == 1:
                if left:
                    self.cursor_col = (self.cursor_col - 1) % self.cols
                if right:
                    self.cursor_col = (self.cursor_col + 1) % self.cols
                if btn_a:
                    self.drop_stone(self.cursor_col, 1)
                    if self.players == 1 and not self.winner:
                        self.root.after(400, self.ai_move)
            else:
                if self.players == 2:
                    if btn_x:
                        self.cursor_col = (self.cursor_col - 1) % self.cols
                    if btn_y:
                        self.cursor_col = (self.cursor_col + 1) % self.cols
                    if btn_a:
                        self.drop_stone(self.cursor_col, 2)
                    if btn_b:
                        self.cursor_col = 3

        self._draw()
        self.root.after(50, self.tick)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        turn_str = "Speler 1 (Jij)" if self.turn == 1 else ("PC" if self.players == 1 else "Speler 2")
        self.draw_hud(f"VIER OP EEN RIJ — Beurt: {turn_str}")

        cell_w, cell_h = 70, 56
        x0 = (W - (self.cols * cell_w)) / 2
        y0 = HUD_H + 35

        cur_x = x0 + self.cursor_col * cell_w + cell_w / 2
        c.create_polygon(cur_x - 10, y0 - 10, cur_x + 10, y0 - 10, cur_x, y0 - 2, fill="#ffd75e")

        c.create_rectangle(x0, y0, x0 + self.cols * cell_w, y0 + self.rows * cell_h, fill="#18202c", outline="#2a384e", width=3)

        for col in range(self.cols):
            for row in range(self.rows):
                cx = x0 + col * cell_w + cell_w / 2
                cy = y0 + row * cell_h + cell_h / 2
                val = self.board[col][row]

                color = "#222a36"
                if val == 1:
                    color = "#4ea3ff"
                elif val == 2:
                    color = "#ff5e5e"

                if (col, row) in self.winning_coords:
                    color = "#ffd75e"

                c.create_oval(cx - 22, cy - 22, cx + 22, cy + 22, fill=color, outline="#101418", width=2)

        if self.winner:
            w_name = "Speler 1" if self.winner == 1 else ("PC" if self.players == 1 else "Speler 2")
            c.create_rectangle(W / 2 - 200, H / 2 - 60, W / 2 + 200, H / 2 + 60, fill="#1c2128", outline="#ffd75e", width=2)
            c.create_text(W / 2, H / 2 - 15, text=f"GEWONNEN: {w_name}!", fill="#ffd75e", font=("Consolas", 18, "bold"), anchor="center")
            c.create_text(W / 2, H / 2 + 20, text="Druk Y of ESC voor hoofdmenu", fill="#a0a8b4", font=("Consolas", 11), anchor="center")

        if self.turn == 1 or self.players == 2:
            if self.turn == 1:
                leg = "Speler 1: LINKS/RECHTS = Kolom selecteren | A = Vallaten | ESC = Hoofdmenu"
            else:
                leg = "Speler 2: X (links) / Y (rechts) | A = Vallaten | B = Reset | ESC = Hoofdmenu"
        else:
            leg = "PC is aan zet... | ESC = Hoofdmenu"
        c.create_text(W / 2, H - 14, text=leg, fill="#7a8290", font=("Consolas", 10), anchor="center")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()