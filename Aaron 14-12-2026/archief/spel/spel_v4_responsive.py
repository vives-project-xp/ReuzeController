# =================================================================
# MEGA CONTROLLER - MULTI-GAMES ARCADE SYSTEEM (RESPONSIVE EDITIE)
#
# Bevat: Hoofdmenu, Sterrenjacht, Pong, Vier op een Rij en Space Invaders.
# Schaalt volledig mee met vensterformaat en luistert naar Arduino + Toetsenbord/Muis.
# =================================================================

import sys
import time
import random
import threading
import tkinter as tk
from tkinter import ttk

# --- Sensor volgorde: EXACT hetzelfde als in de sketch (D2..D9) ---
SENSOR_NAMES = ["OMLAAG", "LINKS", "OMHOOG", "RECHTS", "BTN_B", "BTN_A", "BTN_Y", "BTN_X"]

# Standaard/start resolutie
W, H = 800, 560
HUD_H = 72
BAUD = 115200


def detect_default_port():
    """Zoek automatisch naar de best passende COM-poort (bijv. Arduino)."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    ports = list_ports.comports()
    for p in ports:
        if p.vid == 0x2341:  # Officiële Arduino Vendor ID
            return p.device
    if ports:
        return ports[0].device
    return None


class SerialReader:
    """Leest sensorstatus in een veilige achtergrondthread vanaf de Arduino."""

    def __init__(self, port):
        import serial
        self.port = port
        self.state = {n: 0 for n in SENSOR_NAMES}
        self.last_rx = 0.0
        self.connected = True
        self._lock = threading.Lock()
        try:
            self._ser = serial.Serial(port, BAUD, timeout=0.5)
        except Exception:
            self.connected = False
            self._ser = None
        
        self._stop = False
        if self.connected:
            self._thread = threading.Thread(target=self._reader, daemon=True)
            self._thread.start()

    def _reader(self):
        while not self._stop and self._ser:
            try:
                raw = self._ser.readline()
            except Exception:
                with self._lock:
                    self.connected = False
                break
            if not raw:
                continue
            try:
                line = raw.decode("utf-8", "replace").strip()
                parts = line.split()
                if line.startswith("S") and len(parts) == 9:
                    bits = parts[1:]
                    if all(b in ("0", "1") for b in bits):
                        with self._lock:
                            for name, b in zip(SENSOR_NAMES, bits):
                                self.state[name] = 1 if b == "1" else 0
                            self.last_rx = time.time()
            except Exception:
                pass

    def get_state(self):
        with self._lock:
            return dict(self.state)

    @property
    def alive(self):
        with self._lock:
            return self.connected and (time.time() - self.last_rx) < 1.0

    def close(self):
        self._stop = True
        try:
            if self._ser:
                self._ser.close()
        except Exception:
            pass


class App:
    """Hoofdapplicatie die beheert welk scherm (menu of spel) actief is."""

    def __init__(self, root):
        self.root = root
        self.root.title("Mega Controller - Responsive Arcade Spellen")
        self.root.geometry(f"{W}x{H + 45}")
        self.root.minsize(600, 450)  # Minimale grootte om weergave mooi te houden
        
        self.port = detect_default_port()
        self.reader = None
        self.current_screen = None
        
        if self.port:
            try:
                self.reader = SerialReader(self.port)
            except Exception:
                self.reader = None

        self.show_main_menu()

    def set_port(self, port):
        if self.reader:
            self.reader.close()
            self.reader = None
        if port:
            try:
                self.reader = SerialReader(port)
            except Exception:
                self.reader = None

    def show_main_menu(self):
        if self.current_screen:
            self.current_screen.destroy()
        self.current_screen = MainMenu(self.root, self)

    def start_game(self, game_type, players, port):
        self.set_port(port)
        if self.current_screen:
            self.current_screen.destroy()

        if game_type == 1:
            self.current_screen = InputTestGame(self.root, self, port)
        elif game_type == 2:
            self.current_screen = PongGame(self.root, self, players, port)
        elif game_type == 3:
            self.current_screen = ConnectFourGame(self.root, self, players, port)
        elif game_type == 4:
            self.current_screen = SpaceInvadersGame(self.root, self, port)


class BaseGame:
    """Gedeelde basisklasse met automatische schaalvergroting (responsive canvas)."""
    
    DEMO_KEYS = {
        "Up": "OMHOOG", "w": "OMHOOG", "W": "OMHOOG",
        "Down": "OMLAAG", "s": "OMLAAG", "S": "OMLAAG",
        "Left": "LINKS", "a": "LINKS", "A": "LINKS",
        "Right": "RECHTS", "d": "RECHTS", "D": "RECHTS",
        "1": "BTN_B", "2": "BTN_A", "3": "BTN_Y", "4": "BTN_X",
        "space": "BTN_A", "Return": "BTN_A"
    }

    def __init__(self, root, app, port=None):
        self.root = root
        self.app = app
        self.reader = app.reader

        self.state = {n: 0 for n in SENSOR_NAMES}
        self.prev_state = {n: 0 for n in SENSOR_NAMES}
        self.demo_keys = set()
        self.last_tick = time.time()

        self.bg_color = "#0f121e"
        self.hud_color = "#181d30"

        self.container = tk.Frame(root, bg=self.bg_color)
        self.container.pack(fill="both", expand=True)

        # Canvas past zich automatisch aan bij het verslepen / vergroten van het venster
        self.canvas = tk.Canvas(self.container, bg=self.bg_color, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.toolbar = tk.Frame(self.container, bg=self.hud_color, height=45)
        self.toolbar.pack(fill="x", side="bottom")

        self.cb_var = tk.StringVar()
        self.port_cb = ttk.Combobox(self.toolbar, textvariable=self.cb_var, width=12, state="readonly")
        self.port_cb.pack(side="left", padx=10, pady=8)
        self.refresh_ports()

        tk.Button(self.toolbar, text="Verbinden", command=self.reconnect, bg="#4e8cff", fg="white", font=("Arial", 9, "bold")).pack(side="left", padx=4, pady=8)
        tk.Label(self.toolbar, text="Tegelijk actief: Arduino + Toetsenbord/Muis | ESC of Y = Hoofdmenu", bg=self.hud_color, fg="#8a94b0", font=("Arial", 9)).pack(side="right", padx=15)

        root.bind("<KeyPress>", lambda e: self.on_key(e, True))
        root.bind("<KeyRelease>", lambda e: self.on_key(e, False))
        root.bind("<Escape>", lambda e: self.app.show_main_menu())
        root.bind("y", lambda e: self.app.show_main_menu())
        root.bind("Y", lambda e: self.app.show_main_menu())

    def get_width(self):
        """Geeft de actuele breedte van het canvas terug."""
        w = self.canvas.winfo_width()
        return w if w > 100 else W

    def get_height(self):
        """Geeft de actuele hoogte van het canvas terug."""
        h = self.canvas.winfo_height()
        return h if h > 100 else H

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
        self.app.set_port(port)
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
        # Combineer altijd hardware (indien verbonden) én toetsenbord tegelijkertijd!
        hw_state = self.reader.get_state() if self.reader is not None else {n: 0 for n in SENSOR_NAMES}
        kb_state = self._keyboard_state()
        return {n: (hw_state.get(n, 0) or kb_state.get(n, 0)) for n in SENSOR_NAMES}

    def _screen_alive(self):
        try:
            return self.container.winfo_exists()
        except Exception:
            return False

    def draw_hud(self, title_text=""):
        c = self.canvas
        width = self.get_width()
        
        c.create_rectangle(0, 0, width, HUD_H, fill=self.hud_color, outline="")
        c.create_line(0, HUD_H, width, HUD_H, fill="#2a324d", width=2)

        c.create_text(18, 22, text=title_text, anchor="nw", fill="#ffffff", font=("Arial", 14, "bold"))

        # Sensor lampjes netjes rechts uitgelijnd / meeschalend
        lamp_w, gap, x0, y0 = 54, 4, max(230, width - 680), 18
        for i, name in enumerate(SENSOR_NAMES):
            x = x0 + i * (lamp_w + gap)
            if x + lamp_w > width - 150:
                break  # Voorkom overschrijding bij heel klein scherm
            on = bool(self.state.get(name, 0))
            color = "#00ffcc" if on else "#222a42"
            text_color = "#0f121e" if on else "#6e7b9e"
            c.create_rectangle(x, y0, x + lamp_w, y0 + 32, fill=color, outline="#3b466d", width=1)
            short_name = name.replace("BTN_", "")
            c.create_text(x + lamp_w / 2, y0 + 16, text=short_name, fill=text_color, font=("Arial", 8, "bold"))

        if self.reader is None or not self.reader.alive:
            status, color = "TOETSENBORD / MUID (GEEN HW)", "#ffcc00"
        else:
            status, color = f"VERBONDEN ({self.reader.port}) + HW", "#00ffcc"
        c.create_text(width - 18, HUD_H - 14, text=status, anchor="se", fill=color, font=("Arial", 9, "bold"))

    def destroy(self):
        try:
            self.container.destroy()
        except Exception:
            pass


class MainMenu(BaseGame):
    """Responsive hoofdmenu."""

    def __init__(self, root, app):
        super().__init__(root, app)
        self.selected_row = 0
        self.game_choice = 1  # 1: Sterrenjacht, 2: Pong, 3: Vier op een Rij, 4: Space Invaders
        self.player_choice = 1  # 1: 1 Speler, 2: 2 Spelers
        self.prev_nav_state = {n: 0 for n in SENSOR_NAMES}
        
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.tick()

    def on_canvas_click(self, event):
        width = self.get_width()
        y0 = 175
        for i in range(4):
            box_y = y0 + i * 62
            box_w = min(520, width - 100)
            box_x = (width - box_w) / 2
            if box_x <= event.x <= box_x + box_w and box_y <= event.y <= box_y + 52:
                self.selected_row = i
                self.execute_action()
                break

    def execute_action(self):
        if self.selected_row == 0:
            self.game_choice = (self.game_choice % 4) + 1
        elif self.selected_row == 1:
            self.player_choice = 2 if self.player_choice == 1 else 1
        elif self.selected_row == 2:
            self.app.start_game(self.game_choice, self.player_choice, self.app.port)
        elif self.selected_row == 3:
            self.root.destroy()

    def tick(self):
        if not self._screen_alive():
            self.demo_keys.clear()
            return
            
        self.state = self._current_state()

        up = self.state["OMHOOG"] and not self.prev_nav_state["OMHOOG"]
        down = self.state["OMLAAG"] and not self.prev_nav_state["OMLAAG"]
        left = self.state["LINKS"] and not self.prev_nav_state["LINKS"]
        right = self.state["RECHTS"] and not self.prev_nav_state["RECHTS"]
        btn_a = self.state["BTN_A"] and not self.prev_nav_state["BTN_A"]
        btn_b = self.state["BTN_B"] and not self.prev_nav_state["BTN_B"]

        for k in self.state:
            self.prev_nav_state[k] = self.state[k]

        if up:
            self.selected_row = (self.selected_row - 1) % 4
        if down:
            self.selected_row = (self.selected_row + 1) % 4

        if left or right:
            if self.selected_row == 0:
                self.game_choice = (self.game_choice % 4) + 1
            elif self.selected_row == 1:
                self.player_choice = 2 if self.player_choice == 1 else 1

        if btn_a:
            self.execute_action()
            if self.selected_row == 2:
                return

        if btn_b:
            self.root.destroy()
            return

        self.draw_menu()
        self.root.after(40, self.tick)

    def draw_menu(self):
        c = self.canvas
        c.delete("all")
        width = self.get_width()
        
        self.draw_hud("🕹️ MEGA ARCADE - HOOFDMENU")

        c.create_text(width / 2, 105, text="KIES JOUW FAVORIETE SPEL!", fill="#00ffcc", font=("Arial", 22, "bold"), anchor="center")
        c.create_text(width / 2, 135, text="Arduino hardware én toetsenbord/muis werken tegelijk!", fill="#8a94b0", font=("Arial", 11), anchor="center")

        game_names = {1: "1. Sterrenjacht 🌟", 2: "2. Pong 🏓", 3: "3. Vier op een Rij 🔴", 4: "4. Space Invaders 👾"}

        rows = [
            ("Spel Selectie", game_names[self.game_choice]),
            ("Aantal Spelers", "1 Speler (Tegen Computer)" if self.player_choice == 1 else "2 Spelers"),
            ("🚀  START SPEL", ""),
            ("❌  AFSLUITEN", "")
        ]

        y0 = 175
        box_w = min(520, width - 100)
        box_x = (width - box_w) / 2

        for i, (label, val) in enumerate(rows):
            sel = (i == self.selected_row)
            bg_color = "#252d4a" if sel else "#181d30"
            border_color = "#00ffcc" if sel else "#2a324d"

            c.create_rectangle(box_x, y0 + i * 62, box_x + box_w, y0 + i * 62 + 52, fill=bg_color, outline=border_color, width=2)
            c.create_text(box_x + 30, y0 + i * 62 + 26, text=label, fill="#ffffff" if sel else "#d0d7de", font=("Arial", 13, "bold"), anchor="w")
            if val:
                c.create_text(box_x + box_w - 30, y0 + i * 62 + 26, text=val, fill="#ffcc00" if sel else "#8a94b0", font=("Arial", 13, "bold"), anchor="e")

        c.create_text(width / 2, self.get_height() - 25, text="Tip: Sleep het venster groter of kleiner om responsive te testen!", fill="#6e7b9e", font=("Arial", 9, "italic"), anchor="center")


class InputTestGame(BaseGame):
    """Spel 1: Sterrenjacht (Responsive)."""

    def __init__(self, root, app, port):
        super().__init__(root, app, port)
        self.score = 0
        self.px, self.py = 400, 300
        self.goal = self._new_goal()
        self.boost_until = 0.0
        self.flash_msg = "Vang de sterren met BTN_A of muis!"
        self.flash_until = time.time() + 2.0
        
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<Button-1>", self.on_mouse_click)
        self.tick()

    def _new_goal(self):
        width, height = self.get_width(), self.get_height()
        margin = 60
        return (random.uniform(margin, width - margin), random.uniform(HUD_H + margin, height - margin))

    def flash(self, msg, seconds):
        self.flash_msg = msg
        self.flash_until = time.time() + seconds

    def on_mouse_drag(self, event):
        width, height = self.get_width(), self.get_height()
        self.px = max(25, min(width - 25, event.x))
        self.py = max(HUD_H + 25, min(height - 25, event.y))

    def on_mouse_click(self, event):
        width, height = self.get_width(), self.get_height()
        self.px = max(25, min(width - 25, event.x))
        self.py = max(HUD_H + 25, min(height - 25, event.y))
        self.check_goal_catch()

    def check_goal_catch(self):
        dx = self.px - self.goal[0]
        dy = self.py - self.goal[1]
        if (dx * dx + dy * dy) ** 0.5 < 60:
            self.score += 1
            self.flash("GEWELDIG! +1 PUNT! ⭐", 1.2)
            self.goal = self._new_goal()
        else:
            self.flash("Nog even dichterbij lopen en drukken!", 1.0)

    def tick(self):
        if not self._screen_alive():
            self.demo_keys.clear()
            return
            
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now

        width, height = self.get_width(), self.get_height()
        self.state = self._current_state()
        
        if self.state["BTN_A"] and not self.prev_state["BTN_A"]:
            self.check_goal_catch()
        if self.state["BTN_B"] and not self.prev_state["BTN_B"]:
            self.boost_until = now + 3.0
            self.flash("SUPER BOOST ACTIEF! ⚡", 1.5)
        if self.state["BTN_X"] and not self.prev_state["BTN_X"]:
            self.px, self.py = width / 2, (height + HUD_H) / 2
            self.flash("Terug naar het midden!", 1.0)
        if self.state["BTN_Y"] and not self.prev_state["BTN_Y"]:
            self.score = 0
            self.flash("Score gereset!", 1.0)

        for name in ("BTN_B", "BTN_A", "BTN_Y", "BTN_X"):
            self.prev_state[name] = self.state[name]

        dx = self.state["RECHTS"] - self.state["LINKS"]
        dy = self.state["OMLAAG"] - self.state["OMHOOG"]
        if dx and dy:
            dx *= 0.707
            dy *= 0.707
            
        speed = 380 * 2.2 if now < self.boost_until else 380
        self.px += dx * speed * dt
        self.py += dy * speed * dt
        self.px = max(25, min(width - 25, self.px))
        self.py = max(HUD_H + 25, min(height - 25, self.py))

        self._draw(now)
        self.root.after(30, self.tick)

    def _draw(self, now):
        c = self.canvas
        c.delete("all")
        width, height = self.get_width(), self.get_height()
        
        self.draw_hud(f"🌟 STERRENJACHT — SCORE: {self.score}")

        pulse = 20 + 6 * abs((now % 1) - 0.5)
        c.create_oval(self.goal[0] - pulse, self.goal[1] - pulse,
                      self.goal[0] + pulse, self.goal[1] + pulse,
                      fill="#ffcc00", outline="#ffffff", width=2)
        c.create_text(self.goal[0], self.goal[1], text="★", fill="#3d3000", font=("Arial", 16, "bold"))

        boosting = now < self.boost_until
        color = "#ff4466" if boosting else "#00ffcc"
        s = 36
        c.create_rectangle(self.px - s / 2, self.py - s / 2, self.px + s / 2, self.py + s / 2, fill=color, outline="#ffffff", width=2)
        c.create_text(self.px, self.py, text="🚀", font=("Arial", 14), anchor="center")
        
        if boosting:
            c.create_text(self.px, self.py - s / 2 - 14, text="⚡ BOOST!", fill="#ffcc00", font=("Arial", 10, "bold"))

        if now < self.flash_until:
            c.create_rectangle(width / 2 - 240, height / 2 - 28, width / 2 + 240, height / 2 + 28, fill="#181d30", outline="#00ffcc", width=2)
            c.create_text(width / 2, height / 2, text=self.flash_msg, fill="#ffffff", font=("Arial", 12, "bold"), anchor="center")

        c.create_text(width / 2, height - 14, text="Bewegen = Pijltjes/Sensoren | B = Boost | A = Vangen | X = Midden | Y = Reset | ESC = Menu", fill="#8a94b0", font=("Arial", 9), anchor="center")


class PongGame(BaseGame):
    """Spel 2: Pong (Responsive)."""

    def __init__(self, root, app, players, port):
        super().__init__(root, app, port)
        self.players = players
        self.score1 = 0
        self.score2 = 0

        self.paddle_h = 95
        self.paddle_w = 14
        self.p1_y = 300
        self.p2_y = 300

        self.ball_x = 400
        self.ball_y = 300
        self.ball_vx = 380 * (1 if random.random() > 0.5 else -1)
        self.ball_vy = random.uniform(-250, 250)
        self.winner = None

        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.tick()

    def on_mouse_move(self, event):
        height = self.get_height()
        if not self.winner:
            self.p1_y = max(HUD_H + self.paddle_h / 2, min(height - self.paddle_h / 2, event.y))

    def reset_ball(self, scorer):
        width, height = self.get_width(), self.get_height()
        self.ball_x = width / 2
        self.ball_y = (height + HUD_H) / 2
        self.ball_vx = 380 * (-1 if scorer == 1 else 1)
        self.ball_vy = random.uniform(-250, 250)

    def tick(self):
        if not self._screen_alive():
            self.demo_keys.clear()
            return
            
        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now

        width, height = self.get_width(), self.get_height()
        self.state = self._current_state()

        if not self.winner:
            dy1 = self.state["OMLAAG"] - self.state["OMHOOG"]
            if dy1 != 0:
                self.p1_y += dy1 * 420 * dt
            self.p1_y = max(HUD_H + self.paddle_h / 2, min(height - self.paddle_h / 2, self.p1_y))

            if self.players == 1:
                if self.ball_y < self.p2_y - 8:
                    self.p2_y -= 320 * dt
                elif self.ball_y > self.p2_y + 8:
                    self.p2_y += 320 * dt
            else:
                dy2 = self.state["BTN_Y"] - self.state["BTN_X"]
                self.p2_y += dy2 * 420 * dt
            self.p2_y = max(HUD_H + self.paddle_h / 2, min(height - self.paddle_h / 2, self.p2_y))

            self.ball_x += self.ball_vx * dt
            self.ball_y += self.ball_vy * dt

            if self.ball_y - 10 <= HUD_H:
                self.ball_y = HUD_H + 10
                self.ball_vy *= -1
            elif self.ball_y + 10 >= height:
                self.ball_y = height - 10
                self.ball_vy *= -1

            p1_x = 45
            if (self.ball_x - 10 <= p1_x + self.paddle_w / 2) and (p1_x - self.paddle_w / 2 <= self.ball_x + 10):
                if abs(self.ball_y - self.p1_y) <= self.paddle_h / 2 + 10:
                    self.ball_x = p1_x + self.paddle_w / 2 + 10
                    self.ball_vx *= -1.06
                    offset = (self.ball_y - self.p1_y) / (self.paddle_h / 2)
                    self.ball_vy = offset * 360

            p2_x = width - 45
            if (self.ball_x + 10 >= p2_x - self.paddle_w / 2) and (p2_x + self.paddle_w / 2 >= self.ball_x - 10):
                if abs(self.ball_y - self.p2_y) <= self.paddle_h / 2 + 10:
                    self.ball_x = p2_x - self.paddle_w / 2 - 10
                    self.ball_vx *= -1.06
                    offset = (self.ball_y - self.p2_y) / (self.paddle_h / 2)
                    self.ball_vy = offset * 360

            if self.ball_x < 0:
                self.score2 += 1
                if self.score2 >= 5:
                    self.winner = "Speler 2 (Computer)" if self.players == 1 else "Speler 2"
                else:
                    self.reset_ball(2)
            elif self.ball_x > width:
                self.score1 += 1
                if self.score1 >= 5:
                    self.winner = "Speler 1"
                else:
                    self.reset_ball(1)

        self._draw()
        self.root.after(30, self.tick)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        width, height = self.get_width(), self.get_height()
        
        self.draw_hud(f"🏓 PONG — Speler 1: {self.score1}  |  Speler 2: {self.score2}")

        for y in range(int(HUD_H) + 15, int(height), 30):
            c.create_line(width / 2, y, width / 2, y + 15, fill="#252d4a", width=3)

        c.create_rectangle(45 - self.paddle_w / 2, self.p1_y - self.paddle_h / 2,
                           45 + self.paddle_w / 2, self.p1_y + self.paddle_h / 2,
                           fill="#00ffcc", outline="")

        c.create_rectangle(width - 45 - self.paddle_w / 2, self.p2_y - self.paddle_h / 2,
                           width - 45 + self.paddle_w / 2, self.p2_y + self.paddle_h / 2,
                           fill="#ff4466" if self.players == 2 else "#ffcc00", outline="")

        c.create_oval(self.ball_x - 10, self.ball_y - 10, self.ball_x + 10, self.ball_y + 10, fill="#ffffff", outline="")

        if self.winner:
            c.create_rectangle(width / 2 - 220, height / 2 - 65, width / 2 + 220, height / 2 + 65, fill="#181d30", outline="#ffcc00", width=3)
            c.create_text(width / 2, height / 2 - 20, text=f"🎉 GEWONNEN: {self.winner}!", fill="#ffcc00", font=("Arial", 18, "bold"), anchor="center")
            c.create_text(width / 2, height / 2 + 25, text="Druk op Y of ESC voor het hoofdmenu", fill="#8a94b0", font=("Arial", 11), anchor="center")

        leg = "Speler 1: Muis of ↑↓ sensoren | Speler 2: X / Y knoppen | ESC = Hoofdmenu" if self.players == 2 else "Speler 1: Muis of ↑↓ sensoren | Computer speelt rechts | ESC = Hoofdmenu"
        c.create_text(width / 2, height - 14, text=leg, fill="#8a94b0", font=("Arial", 9), anchor="center")


class ConnectFourGame(BaseGame):
    """Spel 3: Vier op een Rij (Responsive gecentreerd)."""

    def __init__(self, root, app, players, port):
        super().__init__(root, app, port)
        self.players = players
        self.cols = 7
        self.rows = 6
        self.board = [[0 for _ in range(self.rows)] for _ in range(self.cols)]
        self.turn = 1
        self.cursor_col = 3
        self.winner = None
        self.winning_coords = []
        self.prev_input = {n: 0 for n in SENSOR_NAMES}

        self.canvas.bind("<Button-1>", self.on_click)
        self.tick()

    def on_click(self, event):
        if self.winner or self.turn != 1 and self.players == 1:
            return
        width, height = self.get_width(), self.get_height()
        cell_w, cell_h = 70, 56
        x0 = (width - (self.cols * cell_w)) / 2
        y0 = HUD_H + 35
        if x0 <= event.x <= x0 + self.cols * cell_w and y0 <= event.y <= y0 + self.rows * cell_h:
            clicked_col = int((event.x - x0) / cell_w)
            self.cursor_col = clicked_col
            self.drop_stone(self.cursor_col, self.turn)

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
        if self.winner:
            return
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
                        self.root.after(450, self.ai_move)
            else:
                if self.players == 2:
                    if btn_x:
                        self.cursor_col = (self.cursor_col - 1) % self.cols
                    if btn_y:
                        self.cursor_col = (self.cursor_col + 1) % self.cols
                    if btn_a:
                        self.drop_stone(self.cursor_col, 2)

        self._draw()
        self.root.after(50, self.tick)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        width, height = self.get_width(), self.get_height()
        
        turn_str = "Speler 1 (Jij)" if self.turn == 1 else ("Computer AI" if self.players == 1 else "Speler 2")
        self.draw_hud(f"🔴 VIER OP EEN RIJ — Beurt: {turn_str}")

        cell_w, cell_h = 70, 56
        x0 = (width - (self.cols * cell_w)) / 2
        y0 = HUD_H + 35

        cur_x = x0 + self.cursor_col * cell_w + cell_w / 2
        c.create_polygon(cur_x - 12, y0 - 12, cur_x + 12, y0 - 12, cur_x, y0 - 3, fill="#ffcc00")

        c.create_rectangle(x0, y0, x0 + self.cols * cell_w, y0 + self.rows * cell_h, fill="#181d30", outline="#2a324d", width=3)

        for col in range(self.cols):
            for row in range(self.rows):
                cx = x0 + col * cell_w + cell_w / 2
                cy = y0 + row * cell_h + cell_h / 2
                val = self.board[col][row]

                color = "#222a42"
                if val == 1:
                    color = "#00ffcc"
                elif val == 2:
                    color = "#ff4466"

                if (col, row) in self.winning_coords:
                    color = "#ffcc00"

                c.create_oval(cx - 22, cy - 22, cx + 22, cy + 22, fill=color, outline="#0f121e", width=2)

        if self.winner:
            w_name = "Speler 1" if self.winner == 1 else ("Computer AI" if self.players == 1 else "Speler 2")
            c.create_rectangle(width / 2 - 220, height / 2 - 65, width / 2 + 220, height / 2 + 65, fill="#181d30", outline="#ffcc00", width=3)
            c.create_text(width / 2, height / 2 - 20, text=f"🎉 GEWONNEN: {w_name}!", fill="#ffcc00", font=("Arial", 18, "bold"), anchor="center")
            c.create_text(width / 2, height / 2 + 25, text="Druk op Y of ESC voor het hoofdmenu", fill="#8a94b0", font=("Arial", 11), anchor="center")

        if self.turn == 1 or self.players == 2:
            leg = "Speler 1: LINKS/RECHTS = Kolom | A of Muisklik = Steen vallen | ESC = Menu" if self.turn == 1 else "Speler 2: X/Y knoppen = Kolom | A = Steen vallen | ESC = Menu"
        else:
            leg = "Computer is aan zet... | ESC = Hoofdmenu"
        c.create_text(width / 2, height - 14, text=leg, fill="#8a94b0", font=("Arial", 9), anchor="center")


class SpaceInvadersGame(BaseGame):
    """Spel 4: Space Invaders (Responsive)."""

    def __init__(self, root, app, port):
        super().__init__(root, app, port)
        self.score = 0
        self.ship_x = 400
        self.ship_y = 500
        self.bullets = []
        self.aliens = []
        
        self.alien_dir = 1
        self.alien_speed = 35
        self.game_over = False
        self.victory = False

        for r in range(4):
            for c in range(8):
                self.aliens.append({
                    "x": 120 + c * 75,
                    "y": HUD_H + 45 + r * 45,
                    "alive": True
                })

        self.canvas.bind("<Button-1>", self.on_click_shoot)
        self.tick()

    def on_click_shoot(self, event):
        if not self.game_over and not self.victory:
            self.bullets.append([self.ship_x, self.ship_y - 20])

    def tick(self):
        if not self._screen_alive():
            self.demo_keys.clear()
            return

        now = time.time()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now

        width, height = self.get_width(), self.get_height()
        self.ship_y = height - 35
        self.state = self._current_state()

        if self.state["BTN_A"] and not self.prev_state["BTN_A"]:
            if not self.game_over and not self.victory:
                self.bullets.append([self.ship_x, self.ship_y - 20])

        for name in ("BTN_A", "BTN_B", "BTN_X", "BTN_Y"):
            self.prev_state[name] = self.state[name]

        if not self.game_over and not self.victory:
            dx = self.state["RECHTS"] - self.state["LINKS"]
            self.ship_x += dx * 380 * dt
            self.ship_x = max(30, min(width - 30, self.ship_x))

            for b in self.bullets[:]:
                b[1] -= 520 * dt
                if b[1] < HUD_H:
                    self.bullets.remove(b)

            edge_hit = False
            for a in self.aliens:
                if not a["alive"]:
                    continue
                a["x"] += self.alien_dir * self.alien_speed * dt
                if a["x"] > width - 50 or a["x"] < 50:
                    edge_hit = True

                if a["y"] >= self.ship_y - 25:
                    self.game_over = True

            if edge_hit:
                self.alien_dir *= -1
                for a in self.aliens:
                    a["y"] += 15

            for b in self.bullets[:]:
                hit = False
                for a in self.aliens:
                    if a["alive"] and abs(b[0] - a["x"]) < 22 and abs(b[1] - a["y"]) < 18:
                        a["alive"] = False
                        hit = True
                        self.score += 100
                        break
                if hit:
                    self.bullets.remove(b)

            if all(not a["alive"] for a in self.aliens):
                self.victory = True

        self._draw()
        self.root.after(30, self.tick)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        width, height = self.get_width(), self.get_height()
        
        self.draw_hud(f"👾 SPACE INVADERS — SCORE: {self.score}")

        c.create_rectangle(self.ship_x - 22, self.ship_y - 12, self.ship_x + 22, self.ship_y + 12, fill="#00ffcc", outline="#ffffff", width=2)
        c.create_text(self.ship_x, self.ship_y, text="🚀", font=("Arial", 14), anchor="center")

        for b in self.bullets:
            c.create_rectangle(b[0] - 3, b[1] - 8, b[0] + 3, b[1] + 8, fill="#ffcc00", outline="")

        for a in self.aliens:
            if a["alive"]:
                c.create_oval(a["x"] - 18, a["y"] - 14, a["x"] + 18, a["y"] + 14, fill="#ff4466", outline="#ffffff", width=1)
                c.create_text(a["x"], a["y"], text="👾", font=("Arial", 12), anchor="center")

        if self.game_over or self.victory:
            c.create_rectangle(width / 2 - 220, height / 2 - 65, width / 2 + 220, height / 2 + 65, fill="#181d30", outline="#00ffcc" if self.victory else "#ff4466", width=3)
            msg = "🎉 GEWONNEN! VICTORY!" if self.victory else "💥 GAME OVER!"
            c.create_text(width / 2, height / 2 - 20, text=msg, fill="#00ffcc" if self.victory else "#ff4466", font=("Arial", 18, "bold"), anchor="center")
            c.create_text(width / 2, height / 2 + 25, text="Druk op Y of ESC voor het hoofdmenu", fill="#8a94b0", font=("Arial", 11), anchor="center")

        c.create_text(width / 2, height - 14, text="LINKS/RECHTS = Bewegen | A = Schieten (of muisklik) | ESC = Hoofdmenu", fill="#8a94b0", font=("Arial", 9), anchor="center")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()