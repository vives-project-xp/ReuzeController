# =================================================================
# MEGA CONTROLLER - TESTER
#
# Testvenster om de hele controller stap voor stap te controleren:
#   - USB-verbinding met de Master en of er data binnenkomt (±20x per seconde)
#   - alle 10 knoppen (live oplichten + teller per knop)
#   - Bluetooth: verbinden, verbreken en automatisch opnieuw verbinden
#
# Rechts staat een TESTPLAN. Elke stap wordt vanzelf afgevinkt zodra hij lukt.
# Onderaan zie je een logboek met alles wat er gebeurt (met tijd).
#
# Werkt met de Master-sketch (10 knoppen) en de inputtest-sketch (8 knoppen).
#
# Starten:  python spel/controller_tester.py
# Nodig:    pip install pyserial
# =================================================================

import collections
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

try:
    import serial
    import serial.tools.list_ports
except ImportError:          # pyserial niet geïnstalleerd
    serial = None


# ---------------- Instellingen ----------------
BAUD_RATE = 115200        # moet gelijk zijn aan Serial.begin() in de sketch
GEEN_DATA_NA = 0.5        # s zonder data -> waarschuwing
MIN_HZ = 15               # minder updates per seconde dan dit = te traag
ARDUINO_VID = 0x2341      # USB-fabrikantcode van Arduino (om de poort te herkennen)
AUTO = "Automatisch"

# Volgorde = volgorde in de "S ..."-regel van de sketch (zie master.ino)
KNOPPEN = ["OMLAAG", "LINKS", "OMHOOG", "RECHTS", "B", "A", "Y", "X", "START", "SELECT"]
MASTER_KNOPPEN = KNOPPEN[:8]
SLAVE_KNOPPEN = KNOPPEN[8:]
SYMBOOL = {"OMLAAG": "▼", "LINKS": "◀", "OMHOOG": "▲", "RECHTS": "▶",
           "B": "B", "A": "A", "Y": "Y", "X": "X", "START": "START", "SELECT": "SELECT"}

# Het testplan: (sleutel, titel, wat moet je doen)
STAPPEN = [
    ("usb",        "USB-verbinding met de Master",        "Steek de Master in de PC. De poort wordt vanzelf gevonden."),
    ("data",       "Data komt binnen (±20 per seconde)",  "Gebeurt vanzelf als de juiste sketch op de Nano staat."),
    ("master",     "Alle 8 knoppen van de Master werken", "Druk elke pijl en A, B, X, Y één keer in."),
    ("ble",        "Slave verbonden via Bluetooth",       "Geef de Slave stroom en wacht een paar seconden."),
    ("slave",      "Start en Select werken",              "Druk Start en Select op de Slave in."),
    ("verbreek",   "Verbreking gemeld, Start/Select op 0", "Haal de stroom van de Slave. Het melden kan tot ±5 s duren."),
    ("herverbind", "Vanzelf opnieuw verbonden",           "Geef de Slave weer stroom, zonder iets te resetten."),
]
BLE_STAPPEN = ["ble", "slave", "verbreek", "herverbind"]

# ---------------- Kleuren ----------------
BG, PANEEL, KAART, KNOP = "#1e1e2e", "#181825", "#2b2b3c", "#313244"
TEKST, GRIJS, DONKER = "#cdd6f4", "#a6adc8", "#11111b"
GROEN, ROOD, GEEL, BLAUW = "#a6e3a1", "#f38ba8", "#f9e2af", "#89b4fa"
FONT = "Segoe UI"


class TesterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Mega Controller Tester")
        self.root.geometry("1080x700")
        self.root.minsize(980, 640)
        self.root.configure(bg=BG)

        # Communicatie tussen de serial-thread en de UI loopt via deze wachtrij
        # (tkinter mag alleen vanuit de hoofdthread aangepast worden).
        self.q = queue.Queue()
        self.running = True
        self.doel_poort = AUTO
        self.herverbind = threading.Event()   # gezet = serial-thread moet opnieuw verbinden

        self._init_toestand()
        self._bouw_ui()
        self._vernieuw_poorten()

        if serial is None:
            self.log("pyserial ontbreekt! Installeer met:  pip install pyserial", "fout")
        else:
            threading.Thread(target=self._serial_worker, daemon=True).start()

        self.root.after(30, self._tick)

    # =============================================================
    # TOESTAND
    # =============================================================
    def _init_toestand(self):
        self.knop_aan = {k: False for k in KNOPPEN}   # nu ingedrukt?
        self.aantal = {k: 0 for k in KNOPPEN}         # hoe vaak ingedrukt
        self.ingedrukt_op = {}                         # tijdstip van indrukken
        self.getest = set()                            # minstens 1x ingedrukt
        self.stap = {k: None for k, _, _ in STAPPEN}   # None=open, True=ok, False=fout, "nvt"
        self.rx_tijden = collections.deque()           # tijdstippen van ontvangen S-regels
        self.laatste_rx = 0.0
        self.laatste_regel = ""
        self.usb_poort = None                          # None = niet verbonden
        self.ble = None                                # None=onbekend, True=verbonden, False=zoeken
        self.ble_verbroken_op = None
        self.ble_verbrekingen = 0
        self.ble_laatste_herverbind = None
        self.modus = None                              # 8 (inputtest) of 10 (master)

    # =============================================================
    # UI OPBOUWEN
    # =============================================================
    def _bouw_ui(self):
        # ---- Bovenbalk: poortkeuze ----
        top = tk.Frame(self.root, bg=KAART, padx=12, pady=8)
        top.pack(fill="x", padx=12, pady=(12, 6))
        tk.Label(top, text="COM-poort:", font=(FONT, 10, "bold"), bg=KAART, fg=TEKST).pack(side="left")
        self.poort_var = tk.StringVar(value=AUTO)
        self.poort_cb = ttk.Combobox(top, textvariable=self.poort_var, width=40, state="readonly")
        self.poort_cb.pack(side="left", padx=8)
        self._knop(top, "↻ Vernieuwen", self._vernieuw_poorten).pack(side="left", padx=(0, 6))
        self._knop(top, "Verbinden", self._verbind_klik).pack(side="left")
        self._knop(top, "Log wissen", self._wis_log).pack(side="right")
        self._knop(top, "Test opnieuw", self._reset_test).pack(side="right", padx=6)

        # ---- Statuskaarten ----
        status = tk.Frame(self.root, bg=BG)
        status.pack(fill="x", padx=12, pady=6)
        self.k_usb = self._kaart(status, "USB (Master)", 0)
        self.k_data = self._kaart(status, "Data van de Master", 1)
        self.k_ble = self._kaart(status, "Bluetooth (Slave)", 2)
        self.k_sketch = self._kaart(status, "Sketch op de Nano", 3)

        # ---- Midden: links controller + log, rechts testplan ----
        midden = tk.Frame(self.root, bg=BG)
        midden.pack(fill="both", expand=True, padx=12, pady=(6, 12))
        midden.columnconfigure(0, weight=3)
        midden.columnconfigure(1, weight=2)
        midden.rowconfigure(0, weight=1)

        links = tk.Frame(midden, bg=BG)
        links.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        rechts = tk.Frame(midden, bg=PANEEL, padx=14, pady=10)
        rechts.grid(row=0, column=1, sticky="nsew")

        self._bouw_controller(links)
        self._bouw_log(links)
        self._bouw_testplan(rechts)

    def _knop(self, parent, tekst, actie):
        return tk.Button(parent, text=tekst, command=actie, font=(FONT, 9, "bold"),
                         bg=KNOP, fg=TEKST, activebackground=BLAUW, activeforeground=DONKER,
                         relief="flat", padx=10, pady=3, cursor="hand2")

    def _kaart(self, parent, titel, kolom):
        f = tk.Frame(parent, bg=KAART, padx=12, pady=8)
        f.grid(row=0, column=kolom, sticky="nsew", padx=(0 if kolom == 0 else 6, 0))
        parent.columnconfigure(kolom, weight=1, uniform="kaart")
        tk.Label(f, text=titel, font=(FONT, 9), bg=KAART, fg=GRIJS).pack(anchor="w")
        waarde = tk.Label(f, text="–", font=(FONT, 13, "bold"), bg=KAART, fg=TEKST)
        waarde.pack(anchor="w")
        extra = tk.Label(f, text="", font=(FONT, 8), bg=KAART, fg=GRIJS)
        extra.pack(anchor="w")
        return waarde, extra

    def _bouw_controller(self, parent):
        box = tk.Frame(parent, bg=PANEEL, padx=12, pady=10)
        box.pack(fill="x")

        kop = tk.Frame(box, bg=PANEEL)
        kop.pack(fill="x")
        tk.Label(kop, text="Controller", font=(FONT, 11, "bold"), bg=PANEEL, fg=TEKST).pack(side="left")
        self.getest_label = tk.Label(kop, text="", font=(FONT, 9, "bold"), bg=PANEEL, fg=GRIJS)
        self.getest_label.pack(side="right")

        rij = tk.Frame(box, bg=PANEEL)
        rij.pack(pady=(6, 4))
        self.knop_widgets = {}

        dpad = self._groep(rij, "Pijlen (Master)")
        self._maak_knop(dpad, "OMHOOG", 1, 0)
        self._maak_knop(dpad, "LINKS", 0, 1)
        self._maak_knop(dpad, "RECHTS", 2, 1)
        self._maak_knop(dpad, "OMLAAG", 1, 2)

        extra = self._groep(rij, "Extra (Slave via BLE)")
        self._maak_knop(extra, "SELECT", 0, 1, breedte=8)
        self._maak_knop(extra, "START", 1, 1, breedte=8)

        actie = self._groep(rij, "Actieknoppen (Master)")
        self._maak_knop(actie, "X", 1, 0)
        self._maak_knop(actie, "Y", 0, 1)
        self._maak_knop(actie, "A", 2, 1)
        self._maak_knop(actie, "B", 1, 2)

        tk.Label(box, text="Groen = nu ingedrukt  ·  groene tekst = al getest  ·  getal = aantal keer ingedrukt",
                 font=(FONT, 8), bg=PANEEL, fg=GRIJS).pack()
        self.ruw_label = tk.Label(box, text="Laatste regel: –", font=("Consolas", 9),
                                  bg=PANEEL, fg=GRIJS, anchor="w")
        self.ruw_label.pack(fill="x", pady=(4, 0))
        self._teken_knoppen()

    def _groep(self, parent, titel):
        f = tk.LabelFrame(parent, text=f" {titel} ", font=(FONT, 9, "bold"),
                          bg=PANEEL, fg=BLAUW, bd=1, relief="groove", padx=6, pady=4)
        f.pack(side="left", padx=8, fill="y")
        return f

    def _maak_knop(self, parent, naam, col, row, breedte=5):
        lbl = tk.Label(parent, width=breedte, height=2, font=(FONT, 10, "bold"),
                       bg=KNOP, fg=TEKST, relief="raised", bd=2)
        lbl.grid(column=col, row=row, padx=3, pady=3)
        self.knop_widgets[naam] = lbl

    def _bouw_log(self, parent):
        box = tk.Frame(parent, bg=PANEEL, padx=12, pady=10)
        box.pack(fill="both", expand=True, pady=(12, 0))
        kop = tk.Frame(box, bg=PANEEL)
        kop.pack(fill="x")
        tk.Label(kop, text="Logboek", font=(FONT, 11, "bold"), bg=PANEEL, fg=TEKST).pack(side="left")
        self.log_knoppen = tk.BooleanVar(value=True)
        tk.Checkbutton(kop, text="Knopdrukken loggen", variable=self.log_knoppen,
                       font=(FONT, 9), bg=PANEEL, fg=GRIJS, selectcolor=KNOP,
                       activebackground=PANEEL, activeforeground=TEKST).pack(side="right")

        frame = tk.Frame(box, bg=PANEEL)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.log_tekst = tk.Text(frame, height=8, bg=BG, fg=TEKST, font=("Consolas", 9),
                                 relief="flat", wrap="word", state="disabled")
        scroll = ttk.Scrollbar(frame, command=self.log_tekst.yview)
        self.log_tekst.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_tekst.pack(side="left", fill="both", expand=True)
        for tag, kleur in (("info", GRIJS), ("ok", GROEN), ("fout", ROOD), ("warn", GEEL),
                           ("arduino", BLAUW), ("knop", TEKST), ("tijd", "#6c7086")):
            self.log_tekst.tag_configure(tag, foreground=kleur)

    def _bouw_testplan(self, parent):
        tk.Label(parent, text="Testplan", font=(FONT, 11, "bold"), bg=PANEEL, fg=TEKST).pack(anchor="w")
        tk.Label(parent, text="Volg de stappen. Ze worden vanzelf afgevinkt.",
                 font=(FONT, 8), bg=PANEEL, fg=GRIJS).pack(anchor="w", pady=(0, 6))
        self.stap_icoon = {}
        for i, (sleutel, titel, hint) in enumerate(STAPPEN, start=1):
            rij = tk.Frame(parent, bg=PANEEL)
            rij.pack(fill="x", pady=5)
            icoon = tk.Label(rij, text="○", font=(FONT, 14, "bold"), bg=PANEEL, fg=GRIJS, width=2)
            icoon.pack(side="left", anchor="n")
            tekst = tk.Frame(rij, bg=PANEEL)
            tekst.pack(side="left", fill="x", expand=True)
            tk.Label(tekst, text=f"{i}. {titel}", font=(FONT, 10, "bold"), bg=PANEEL, fg=TEKST,
                     anchor="w", justify="left").pack(fill="x")
            tk.Label(tekst, text=hint, font=(FONT, 8), bg=PANEEL, fg=GRIJS, anchor="w",
                     justify="left", wraplength=330).pack(fill="x")
            self.stap_icoon[sleutel] = icoon
        self.eind_label = tk.Label(parent, text="", font=(FONT, 12, "bold"), bg=PANEEL, fg=GROEN)
        self.eind_label.pack(anchor="w", pady=(14, 0))

    # =============================================================
    # KNOPPEN IN DE UI
    # =============================================================
    def _vernieuw_poorten(self):
        poorten = []
        if serial is not None:
            for p in serial.tools.list_ports.comports():
                poorten.append(f"{p.device} - {p.description}")
        self.poort_cb["values"] = [AUTO] + poorten
        if self.poort_var.get() not in self.poort_cb["values"]:
            self.poort_var.set(AUTO)

    def _verbind_klik(self):
        keuze = self.poort_var.get()
        self.doel_poort = AUTO if keuze == AUTO else keuze.split(" - ")[0]
        self.log(f"Verbinden met: {self.doel_poort}", "info")
        self.herverbind.set()

    def _reset_test(self):
        poort, ble, modus = self.usb_poort, self.ble, self.modus
        self._init_toestand()
        self.usb_poort, self.ble, self.modus = poort, ble, modus
        if poort:
            self._zet_stap("usb", True)
        if ble:
            self._zet_stap("ble", True)
        if modus == 8:
            for k in BLE_STAPPEN:
                self._zet_stap(k, "nvt")
        self._teken_knoppen()
        self._teken_stappen()
        self.log("──── Test opnieuw gestart ────", "info")

    def _wis_log(self):
        self.log_tekst.configure(state="normal")
        self.log_tekst.delete("1.0", "end")
        self.log_tekst.configure(state="disabled")

    # =============================================================
    # SERIAL-THREAD (draait op de achtergrond)
    # =============================================================
    def _kies_poort(self):
        if self.doel_poort != AUTO:
            return self.doel_poort
        for p in serial.tools.list_ports.comports():
            omschrijving = (p.description or "").lower()
            if p.vid == ARDUINO_VID or "arduino" in omschrijving or "nano" in omschrijving:
                return p.device
        return None

    def _serial_worker(self):
        while self.running:
            self.herverbind.clear()
            poort = self._kies_poort()
            if not poort:
                self.q.put(("usb", None, "Geen Arduino gevonden. Opnieuw zoeken..."))
                self.herverbind.wait(1.5)
                continue
            try:
                ser = serial.Serial(poort, BAUD_RATE, timeout=0.2)
            except Exception as e:
                self.q.put(("usb", None, f"Kan {poort} niet openen ({e}). Is de serial monitor nog open?"))
                self.herverbind.wait(2)
                continue

            self.q.put(("usb", poort, f"Verbonden met {poort}"))
            try:
                while self.running and not self.herverbind.is_set():
                    raw = ser.readline()
                    if raw:
                        self.q.put(("regel", raw.decode("utf-8", "replace").strip(), time.time()))
                melding = f"Verbinding met {poort} gesloten"
            except Exception:
                melding = f"Verbinding met {poort} verbroken (USB-kabel los?)"
            finally:
                try:
                    ser.close()
                except Exception:
                    pass
            self.q.put(("usb", None, melding))
            if not self.herverbind.is_set():
                self.herverbind.wait(1)

    # =============================================================
    # UI-LUS: verwerkt berichten van de thread (elke 30 ms)
    # =============================================================
    def _tick(self):
        for _ in range(500):
            try:
                item = self.q.get_nowait()
            except queue.Empty:
                break
            if item[0] == "usb":
                self._usb_gebeurtenis(item[1], item[2])
            elif item[0] == "regel":
                self._verwerk_regel(item[1], item[2])
        self._teken_status()
        if self.running:
            self.root.after(30, self._tick)

    def _usb_gebeurtenis(self, poort, melding):
        if poort:
            self.usb_poort = poort
            self.log(melding, "ok")
            self._zet_stap("usb", True)
        else:
            was_verbonden = self.usb_poort is not None
            self.usb_poort = None
            self.ble = None
            # Zonder USB kunnen we de Bluetooth-hertijd niet eerlijk meten
            self.ble_verbroken_op = None
            for k in KNOPPEN:
                self.knop_aan[k] = False
            self._teken_knoppen()
            # Dezelfde melding ("Geen Arduino gevonden", "Kan COMx niet openen")
            # niet elke 1,5-2 s opnieuw in het logboek zetten
            if was_verbonden or self._laatste_log != melding:
                self.log(melding, "fout" if was_verbonden else "warn")

    def _verwerk_regel(self, regel, t):
        if not regel:
            return
        if regel.startswith("#"):
            self._verwerk_melding(regel)
        elif regel.startswith("S"):
            self._verwerk_knoppen(regel, t)
        else:
            self.log(f"Onbekende regel: {regel}", "warn")

    def _verwerk_melding(self, regel):
        """Statusmeldingen van de Arduino (regels die met '#' beginnen)."""
        laag = regel.lower()
        if laag.startswith("# ble status"):
            # Periodieke melding (elke 2 s): niet loggen, alleen status bijwerken
            self._zet_ble("verbonden" in laag)
            return
        self.log(f"Arduino: {regel[1:].strip()}", "fout" if "fout" in laag else "arduino")
        if "verbroken" in laag:
            self._zet_ble(False)
        elif "verbonden" in laag and "slave" in laag:
            self._zet_ble(True)
        elif "zoeken" in laag:
            self._zet_ble(False)

    def _verwerk_knoppen(self, regel, t):
        """Regel 'S 0 1 0 ...' -> knoppenstatus bijwerken."""
        bits = regel.split()[1:]
        if len(bits) not in (8, 10) or any(b not in ("0", "1") for b in bits):
            self.log(f"Ongeldige knoppenregel: {regel}", "warn")
            return

        if self.modus != len(bits):
            self.modus = len(bits)
            if self.modus == 10:
                self.log("Sketch herkend: Master (10 knoppen)", "ok")
                for k in BLE_STAPPEN:
                    if self.stap[k] == "nvt":
                        self._zet_stap(k, None)
            else:
                self.log("Sketch herkend: inputtest (8 knoppen, geen Bluetooth)", "info")
                for k in BLE_STAPPEN:
                    self._zet_stap(k, "nvt")

        self.rx_tijden.append(t)
        self.laatste_rx = t
        self.laatste_regel = regel

        veranderd = False
        for naam, b in zip(KNOPPEN, bits):
            nu = b == "1"
            if nu == self.knop_aan[naam]:
                continue
            veranderd = True
            self.knop_aan[naam] = nu
            if nu:
                self.aantal[naam] += 1
                self.getest.add(naam)
                self.ingedrukt_op[naam] = t
                if self.log_knoppen.get():
                    self.log(f"{naam} ingedrukt", "knop")
            else:
                duur = int((t - self.ingedrukt_op.get(naam, t)) * 1000)
                if self.log_knoppen.get():
                    self.log(f"{naam} los (vastgehouden {duur} ms)", "knop")

        if veranderd:
            self._teken_knoppen()
            if all(k in self.getest for k in MASTER_KNOPPEN):
                self._zet_stap("master", True)
            if all(k in self.getest for k in SLAVE_KNOPPEN):
                self._zet_stap("slave", True)

    def _zet_ble(self, verbonden):
        oud = self.ble
        if verbonden == oud:
            return
        self.ble = verbonden
        if verbonden:
            if self.ble_verbroken_op is not None:
                duur = time.time() - self.ble_verbroken_op
                self.ble_laatste_herverbind = duur
                self.ble_verbroken_op = None
                self.log(f"Slave vanzelf opnieuw verbonden na {duur:.1f} s", "ok")
                self._zet_stap("herverbind", True)
            else:
                self.log("Slave is verbonden", "ok")
            self._zet_stap("ble", True)
        elif oud is True:
            # Echte verbreking (we waren verbonden)
            self.ble_verbroken_op = time.time()
            self.ble_verbrekingen += 1
            self.log("Slave verbroken. De Master zoekt opnieuw...", "warn")
            self.root.after(400, self._controleer_niet_hangen)

    def _controleer_niet_hangen(self):
        """Na een verbreking moeten Start en Select op 0 staan."""
        if not self.knop_aan["START"] and not self.knop_aan["SELECT"]:
            self.log("Start/Select staan netjes op 0 na de verbreking", "ok")
            self._zet_stap("verbreek", True)
        else:
            self.log("Start/Select blijven HANGEN na de verbreking!", "fout")
            self._zet_stap("verbreek", False)

    # =============================================================
    # TEKENEN
    # =============================================================
    def _teken_knoppen(self):
        for naam, lbl in self.knop_widgets.items():
            tekst = f"{SYMBOOL[naam]}\n{self.aantal[naam]}×"
            if self.knop_aan[naam]:
                lbl.config(text=tekst, bg=GROEN, fg=DONKER, relief="sunken")
            elif naam in self.getest:
                lbl.config(text=tekst, bg=KNOP, fg=GROEN, relief="raised")
            else:
                lbl.config(text=tekst, bg=KNOP, fg=TEKST, relief="raised")
        totaal = 8 if self.modus == 8 else 10
        aantal = len([k for k in self.getest if k in KNOPPEN[:totaal]])
        self.getest_label.config(text=f"Getest: {aantal}/{totaal} knoppen",
                                 fg=GROEN if aantal == totaal else GRIJS)

    def _zet_stap(self, sleutel, waarde):
        if self.stap[sleutel] == waarde:
            return
        self.stap[sleutel] = waarde
        self._teken_stappen()

    def _teken_stappen(self):
        for sleutel, icoon in self.stap_icoon.items():
            w = self.stap[sleutel]
            if w is True:
                icoon.config(text="✔", fg=GROEN)
            elif w is False:
                icoon.config(text="✘", fg=ROOD)
            elif w == "nvt":
                icoon.config(text="–", fg=GRIJS)
            else:
                icoon.config(text="○", fg=GRIJS)
        if all(self.stap[k] in (True, "nvt") for k in self.stap):
            self.eind_label.config(text="✔ Alles getest en in orde!", fg=GROEN)
        elif any(self.stap[k] is False for k in self.stap):
            self.eind_label.config(text="✘ Er ging iets mis, zie het logboek", fg=ROOD)
        else:
            self.eind_label.config(text="")

    def _teken_status(self):
        nu = time.time()
        while self.rx_tijden and nu - self.rx_tijden[0] > 1.0:
            self.rx_tijden.popleft()
        hz = len(self.rx_tijden)

        # USB
        if self.usb_poort:
            self._zet_kaart(self.k_usb, f"Verbonden ●", GROEN, self.usb_poort)
        else:
            self._zet_kaart(self.k_usb, "Niet verbonden ○", ROOD, f"Poort: {self.doel_poort}")

        # Data
        if not self.usb_poort:
            self._zet_kaart(self.k_data, "–", GRIJS, "")
        elif nu - self.laatste_rx > GEEN_DATA_NA:
            self._zet_kaart(self.k_data, "GEEN DATA", ROOD, "Verkeerde sketch of baudrate? (115200)")
        else:
            kleur = GROEN if hz >= MIN_HZ else GEEL
            self._zet_kaart(self.k_data, f"{hz} per seconde", kleur,
                            "In orde" if hz >= MIN_HZ else "Trager dan verwacht (±20)")
            if hz >= MIN_HZ:
                self._zet_stap("data", True)

        # Bluetooth
        extra = ""
        if self.ble_verbrekingen:
            extra = f"{self.ble_verbrekingen}× verbroken"
            if self.ble_laatste_herverbind is not None:
                extra += f" · terug na {self.ble_laatste_herverbind:.1f} s"
        if self.modus == 8:
            self._zet_kaart(self.k_ble, "n.v.t.", GRIJS, "inputtest-sketch heeft geen Bluetooth")
        elif not self.usb_poort or self.ble is None:
            self._zet_kaart(self.k_ble, "Onbekend", GRIJS, extra or "wacht op melding van de Master")
        elif self.ble:
            self._zet_kaart(self.k_ble, "Verbonden ●", GROEN, extra)
        elif self.ble_verbroken_op is not None:
            weg = nu - self.ble_verbroken_op
            self._zet_kaart(self.k_ble, "Zoeken... ○", GEEL, f"al {weg:.0f} s weg · {extra}")
        else:
            self._zet_kaart(self.k_ble, "Zoeken... ○", GEEL, extra or "zet de Slave aan")

        # Sketch
        if self.modus == 10:
            self._zet_kaart(self.k_sketch, "Master", GROEN, "10 knoppen (8 + Start/Select)")
        elif self.modus == 8:
            self._zet_kaart(self.k_sketch, "Inputtest", BLAUW, "8 knoppen, zonder Bluetooth")
        else:
            self._zet_kaart(self.k_sketch, "–", GRIJS, "")

        self.ruw_label.config(text=f"Laatste regel: {self.laatste_regel or '–'}")

    @staticmethod
    def _zet_kaart(kaart, tekst, kleur, extra):
        waarde, onder = kaart
        if waarde.cget("text") != tekst or waarde.cget("fg") != kleur:
            waarde.config(text=tekst, fg=kleur)
        if onder.cget("text") != extra:
            onder.config(text=extra)

    # =============================================================
    # LOGBOEK
    # =============================================================
    _laatste_log = ""

    def log(self, tekst, soort="info"):
        self._laatste_log = tekst
        t = time.time()
        stempel = time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"
        self.log_tekst.configure(state="normal")
        self.log_tekst.insert("end", stempel + "  ", "tijd")
        self.log_tekst.insert("end", tekst + "\n", soort)
        # Maximaal ±1000 regels bewaren
        if int(self.log_tekst.index("end-1c").split(".")[0]) > 1000:
            self.log_tekst.delete("1.0", "200.0")
        self.log_tekst.configure(state="disabled")
        self.log_tekst.see("end")

    def sluit_af(self):
        self.running = False
        self.herverbind.set()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = TesterApp(root)
    root.protocol("WM_DELETE_WINDOW", app.sluit_af)
    root.mainloop()
