# Mega Controller

Een zelfgebouwde, extra grote spelcontroller op basis van **Arduino Nano 33 BLE**, met een
set Python-spelletjes (Mega Arcade) die je ermee bestuurt.

- **Master-Nano** (met USB in de laptop, pc of arcadekast): 8 knoppen/sensoren — 4 richtingen + A, B, X, Y.
- **Slave-Nano** (alleen in de stroom: USB-lader of powerbank; praat draadloos via Bluetooth LE met de Master):
  2 extra knoppen — Start en Select.
- **PC**: Python-spel leest de knoppen uit via de seriële poort (USB).

```
 [Slave Nano] --BLE--> [Master Nano] --USB--> [PC: mega_arcade_kids.py]
  Start/Select          8 knoppen              speelt de spellen
```

**Inhoud**
1. [⚠️ Eerst lezen: zo werk je met de controller](#eerst-lezen-zo-werk-je-met-de-controller)
   - [Master en Slave: wat gaat waar?](#master-en-slave-wat-gaat-waar)
   - [Vaste werkwijze: altijd eerst testen](#vaste-werkwijze-altijd-eerst-testen)
   - [Checklist controllertest](#checklist-controllertest)
   - [Tips voor het afregelen van de knoppen](#tips-voor-het-afregelen-van-de-knoppen)
2. [Mappenstructuur](#mappenstructuur)
3. [Benodigdheden](#benodigdheden)
4. [Bedrading](#bedrading)
5. [Bouwen en uploaden](#bouwen-en-uploaden-in-vs-code)
6. [Communicatieprotocol](#communicatieprotocol-arduino--pc)
7. [De controller testen](#de-controller-testen-spelcontroller_testerpy)
8. [De spellen](#de-spellen-spelmega_arcade_kidspy)
9. [Problemen oplossen](#problemen-oplossen)

---

## Eerst lezen: zo werk je met de controller

De Mega Controller is groot en wordt stevig gebruikt (door kinderen!). Draden kunnen loskomen,
een microswitch kan verschuiven en een knop kan na een tijd gaan "denderen". Het spel merkt dat
niet op. Een kind merkt alleen dat "het niet werkt". Daarom de gouden regel:

> **🟢 Doe ALTIJD eerst een controllertest voordat er gespeeld wordt.**
> Het duurt maar 1 minuut en je weet meteen of alle 10 knoppen goed binnenkomen.

### Master en Slave: wat gaat waar?

De controller bestaat uit **twee Arduino's** die elk iets anders doen:

| Arduino    | Knoppen                          | Waar steek je hem in?                                           |
|------------|----------------------------------|-----------------------------------------------------------------|
| **Master** | 8 knoppen: 4 pijlen + A, B, X, Y | Met USB in **het toestel waarop gespeeld wordt**: de laptop, pc of arcadekast |
| **Slave**  | 2 knoppen: Start en Select       | **Alleen in de stroom**: een USB-lader (stopcontact) of een powerbank |

```
   Stopcontact / powerbank                     Laptop / pc / arcadekast
            │ (alleen stroom)                          │ (USB: stroom + data)
      [ SLAVE ]  ~~~~~~~ Bluetooth ~~~~~~~>      [ MASTER ]
     Start/Select                               8 knoppen
```

- De **Slave hoeft nooit in de laptop**. Hij stuurt Start/Select draadloos (Bluetooth) naar de
  Master. De laptop "ziet" alleen de Master. Alleen om nieuwe code op de Slave te zetten (uploaden)
  steek je hem tijdelijk in de pc.
- De **Master** krijgt stroom én data via dezelfde USB-kabel. Hij hoeft geen aparte voeding.
- **Volgorde maakt niet uit.** De Master zoekt zelf naar de Slave en verbindt automatisch, ook
  als de Slave later aangezet wordt of even zonder stroom valt. Dat duurt een paar seconden.
- Houd de Slave **in de buurt** van de Master, liefst binnen een paar meter zonder metalen wand ertussen.
- **Powerbank?** Sommige powerbanks schakelen vanzelf uit als er weinig stroom gevraagd wordt.
  Gaan Start/Select na een tijdje niet meer? Gebruik dan een gewone USB-lader in het stopcontact.
- Werkt alles behalve Start/Select? Dan is het bijna altijd de Slave: heeft hij stroom
  (lampje aan) en staat hij dichtbij genoeg? In de controller tester zie je of hij verbonden is.

### Vaste werkwijze: altijd eerst testen

1. **Aansluiten**: steek de **Master** met USB in de laptop/pc/arcade en steek de **Slave** in een
   USB-lader of powerbank (zie [Master en Slave: wat gaat waar?](#master-en-slave-wat-gaat-waar)).
2. **Controller tester starten**: in VS Code via `Ctrl+Shift+P` → *Tasks: Run Task* →
   **Spel: Controller tester starten** (of `python spel/controller_tester.py`).
3. **Checklist hieronder doorlopen**: het testplan rechts in het venster vinkt de stappen vanzelf af.
4. **Tester sluiten**: dit is belangrijk, want anders blijft de COM-poort bezet en vindt het spel de controller niet.
5. **Spel starten**: *Tasks: Run Task* → **Spel: Mega Arcade starten**.
   Rechtsboven in het spel moet een groen bolletje met **Controller** staan.
   Staat er een oranje **Toetsenbord**? Dan is de controller niet verbonden: kies de poort in de onderbalk en klik *Verbinden*.

> 💡 Ook tijdens het spelen kun je snel controleren: in de knoppenbalk onderaan het scherm
> licht elke knop geel op als je hem indrukt. Licht hij niet op, dan komt hij niet binnen.

### Checklist controllertest

| ✔ | Wat controleer je                        | Goed als…                                                        |
|---|------------------------------------------|------------------------------------------------------------------|
| ☐ | USB-verbinding                           | Statuskaart USB is groen                                         |
| ☐ | Data komt binnen                         | ±**20 berichten per seconde**                                    |
| ☐ | Bluetooth (Slave)                        | Status **verbonden**                                             |
| ☐ | Elke knop **één keer** kort indrukken    | Alle 10 knoppen lichten groen op en de teller gaat **precies +1** omhoog |
| ☐ | Elke knop **vasthouden** (±2 s)          | Knop blijft de hele tijd groen, niet flikkeren                   |
| ☐ | **Loslaten**                             | Knop gaat meteen uit; geen enkele knop staat groen zonder dat je drukt |
| ☐ | Juiste knop                              | Je drukt *Links* en op het scherm licht ook *Links* op (niet een andere) |
| ☐ | Start / Select (Slave)                   | Beide lichten op. Slave even uit en aan: verbindt vanzelf opnieuw  |

Lukt een stap niet? Kijk bij de tips hieronder of bij [Problemen oplossen](#problemen-oplossen).

### Tips voor het afregelen van de knoppen

**Wat zie je in de tester en wat doe je eraan?**

| Wat zie je in de tester                                   | Oorzaak                                     | Wat doe je |
|-----------------------------------------------------------|---------------------------------------------|------------|
| Eén keer drukken telt als **2 of meer**                   | De knop **dendert** (contact stuitert)      | Verhoog `DEBOUNCE_DELAY` in de sketch (zie hieronder), bv. van `50` naar `80` |
| Snel na elkaar tikken wordt **niet altijd** geteld        | Debounce staat te hoog                      | Verlaag `DEBOUNCE_DELAY`, bv. naar `30`. Niet lager dan ±20 ms |
| Knop staat **altijd aan** en gaat uit als je drukt        | Draad zit op **NC** i.p.v. **NO**           | Draad verplaatsen naar het NO-lipje van de microswitch |
| Knop **flikkert** aan/uit zonder dat iemand drukt         | Losse draad, slecht GND-contact of lange draad naast andere kabels | Draad en GND opnieuw vastzetten/solderen. Signaal- en GND-draad samen in elkaar draaien. Lange draden zo kort mogelijk |
| Knop reageert **alleen als je hard of precies in het midden drukt** | Mechanisch: microswitch zit te ver van de knop/plaat | Microswitch dichter bij de knop zetten of het hendeltje een klein beetje bijbuigen. Je moet een duidelijke "klik" horen |
| Knop reageert **al als je hem bijna aanraakt** of blijft hangen | Microswitch zit te dicht of klemt          | Microswitch iets verder zetten; kijk of de knop vrij terugveert |
| **Verkeerde knop** licht op                               | Draden op de verkeerde pin                   | Vergelijk met het [aansluitschema](docs/aansluitschema.png) en wissel de draden |
| Knop doet **helemaal niets**                              | Draad los, of knop niet aan GND             | Beide draden controleren (pin + GND). Test de knop eventueel los met een multimeter (doorgangstest) |
| Start/Select reageren **traag of soms niet**              | Bluetooth: Slave te ver of lege voeding     | Slave dichter bij de Master, verse batterij/voeding. In de tester zie je hoe lang opnieuw verbinden duurt |
| Berichten per seconde **veel lager dan 20**               | Verkeerde sketch of trage/slechte USB-kabel | Juiste sketch (`master`) uploaden; andere USB-kabel of poort proberen |

**De debounce aanpassen** (alleen als een knop dendert of te traag is):
1. Open de sketch: `arduino/master/master.ino` (de 8 knoppen), `arduino/slave/slave.ino` (Start/Select)
   of `arduino/inputtest/inputtest.ino`.
2. Zoek deze regel en pas het getal aan (in milliseconden):
   ```cpp
   const unsigned long DEBOUNCE_DELAY = 50;   // ms
   ```
   - **Hoger** (bv. 80) = minder dubbele tellingen, maar iets trager.
   - **Lager** (bv. 30) = sneller, maar meer kans op dubbel tellen.
   - Blijf tussen **20 en 100 ms**. Voor de meeste arcadeknoppen is 50 prima.
3. Opnieuw uploaden (*Arduino: Bouwen & Uploaden*) en **opnieuw testen** met de controller tester.

**Algemene tips**
- Verander **één ding tegelijk** en test daarna meteen opnieuw. Zo weet je wat geholpen heeft.
- Gebruik het **logboek** in de tester: daar zie je per knop hoe lang hij ingedrukt was. Zie je bij
  één druk heel korte stukjes van een paar ms? Dan dendert de knop.
- Zit een knop mechanisch los? Eerst vastzetten, pas daarna aan de software sleutelen.
  Debounce lost geen losse draad op.
- Plak een stukje tape met de naam (A, B, X, Y, pijlen) bij elke knop. Geef de knoppen op het scherm
  dezelfde kleur als de echte knoppen via `BTN_STYLE` bovenaan `spel/mega_arcade_kids.py`.
- Na transport of een verbouwing van de controller: **altijd** de volledige checklist opnieuw doen.

---

## Mappenstructuur

```
Mega Controller/
├── README.md                 ← dit bestand
├── arduino/
│   ├── master/master.ino     ← 8 knoppen + ontvangt Start/Select via BLE, stuurt alles naar PC
│   ├── slave/slave.ino       ← 2 knoppen (Start/Select), zendt via BLE naar de Master
│   └── inputtest/inputtest.ino ← losse Nano zónder BLE, alleen de 8 knoppen (eenvoudige test)
├── spel/
│   ├── mega_arcade_kids.py   ← HET SPEL: menu, Sterrenjacht, Pong, Vier op een Rij, Space Invaders
│   ├── controller_tester.py  ← testvenster: toont live welke van de 10 knoppen ingedrukt zijn
│   └── requirements.txt      ← Python-pakketten (pyserial)
├── docs/aansluitschema.png   ← schema: hoe alles aangesloten is (ook als .svg)
├── docs/maak_aansluitschema.py ← tekent het schema opnieuw (na het wijzigen van een pin)
├── archief/                  ← oude versies, alleen ter referentie (niet meer gebruiken)
└── .vscode/tasks.json        ← knoppen in VS Code om te bouwen/uploaden/starten
```

> **Waarom elke sketch in een eigen map?** De Arduino-tools compileren *alle* `.ino`-bestanden
> in één map samen. Twee sketches in één map geven dus fouten als `redefinition of 'setup()'`.
> Daarom: één map per sketch, en de map heet hetzelfde als het `.ino`-bestand.

---

## Benodigdheden

### Hardware
- 2× Arduino Nano 33 BLE (1× Master, 1× Slave) — of 1× als je alleen `inputtest` gebruikt
- 10 knoppen / sensoren
- USB-kabel voor de Master (en voor het uploaden naar de Slave), voeding voor de Slave

### Software (eenmalig installeren)
1. **Arduino CLI** — staat in `C:\Program Files\Arduino CLI\`
2. Board-pakket en library:
   ```
   arduino-cli core install arduino:mbed_nano
   arduino-cli lib install ArduinoBLE
   ```
3. **Python 3** + pyserial:
   ```
   pip install -r spel/requirements.txt
   ```

---

## Bedrading

![Aansluitschema](docs/aansluitschema.png)

*(Scherpe versie om in te zoomen: [docs/aansluitschema.svg](docs/aansluitschema.svg))*

Alle knoppen gebruiken de **interne pull-up** (`INPUT_PULLUP`). Sluit elke knop aan
**tussen de pin en GND** — geen weerstand nodig. Ingedrukt = `LOW` = `1` naar de PC.

- Elke knop krijgt **2 draden**: een gekleurde naar zijn pin en een zwarte naar GND.
- Alle zwarte draden komen samen op één **GND-pin**; die zit op de Nano direct naast D2.
- **Arcadeknop met microswitch (3 lipjes):** gebruik **COM** en **NO**, niet NC
  (op NC werkt de knop omgekeerd).
- **Kleine drukknop met 4 pootjes:** neem 2 pootjes die **schuin tegenover elkaar** staan.
- Gebruik de 5V-pin niet: op de Nano 33 BLE geeft die standaard geen stroom.

Pin veranderd in een sketch? Pas de lijsten bovenaan `docs/maak_aansluitschema.py` aan en
draai `python docs/maak_aansluitschema.py` om het schema (SVG + PNG) opnieuw te maken.

### Master
| Pin | Knop    |
|-----|---------|
| D2  | OMLAAG  |
| D3  | LINKS   |
| D4  | OMHOOG  |
| D5  | RECHTS  |
| D6  | B       |
| D7  | A       |
| D8  | Y       |
| D9  | X       |

### Slave
| Pin | Knop   |
|-----|--------|
| D2  | Start  |
| D3  | Select |

---

## Bouwen en uploaden (in VS Code)

`Ctrl+Shift+P` → **Tasks: Run Task** → kies:

| Taak                                | Wat het doet                                       |
|-------------------------------------|----------------------------------------------------|
| Arduino: Aangesloten boards tonen   | Laat zien op welke COM-poort je Nano zit           |
| Arduino: Bouwen                     | Compileert de gekozen sketch (ook `Ctrl+Shift+B`)  |
| Arduino: Bouwen & Uploaden          | Compileert en zet hem op de Nano                   |
| Arduino: Schoon bouwen (clean)      | Compileert alles opnieuw vanaf nul (bij rare fouten) |
| Arduino: Serial monitor             | Toont wat de Nano stuurt (115200 baud)             |
| Spel: Mega Arcade starten           | Start het spel                                     |
| Spel: Controller tester starten     | Start het testvenster                              |

Je kiest telkens **welke sketch** (`master` / `slave` / `inputtest`) en bij uploaden **welke COM-poort**.

Of via de terminal, bijvoorbeeld:
```
arduino-cli compile --fqbn arduino:mbed_nano:nano33ble --upload --port COM8 arduino/master
```

> Tip: sluit de serial monitor en het spel vóór het uploaden, anders is de COM-poort bezet.

### Volgorde de eerste keer
1. Sluit de **Slave** aan → upload `slave`.
2. Sluit de **Master** aan → upload `master`.
3. Geef de Slave stroom. De Master zoekt automatisch; in de serial monitor zie je
   `# BLE Slave verbonden!`.
4. Start het spel of de controller tester.

---

## Communicatieprotocol (Arduino → PC)

De Master stuurt ±20× per seconde (en direct bij elke verandering) één tekstregel:

```
S <omlaag> <links> <omhoog> <rechts> <b> <a> <y> <x> <start> <select>
```
`1` = ingedrukt, `0` = los. Voorbeeld — A en Start ingedrukt:
```
S 0 0 0 0 0 1 0 0 1 0
```
De `inputtest`-sketch stuurt dezelfde regel maar **zonder** de laatste twee (8 waarden).
Regels die met `#` beginnen zijn statusmeldingen (bijv. `# BLE Slave verbonden!`).
Elke 2 seconden stuurt de Master ook `# BLE status: verbonden` of `# BLE status: zoeken`.

Tussen Slave en Master (BLE):
- Service UUID: `19B10000-E8F2-537E-4F6C-D104768A1214`
- Characteristic: `19B10001-…` — 2 bytes: `[start, select]`, met notify
- Slave-naam: `NanoController_Extra` (de Master verbindt alleen met deze naam)

---

## De controller testen (`spel/controller_tester.py`)

Start met de taak **Spel: Controller tester starten** (of `python spel/controller_tester.py`).
Sluit eerst de serial monitor, anders is de COM-poort bezet.

- **Statuskaarten bovenaan:** USB-verbinding, hoeveel berichten per seconde binnenkomen
  (moet ±20 zijn), Bluetooth-status van de Slave en welke sketch er op de Nano staat.
- **Controller:** knoppen worden groen als je ze indrukt. Het getal toont hoe vaak.
  Telt één druk als 2 of meer? Dan dendert de knop.
- **Testplan (rechts):** 7 stappen die vanzelf afgevinkt worden, van USB tot
  "Slave uit en weer aan → vanzelf opnieuw verbonden" (inclusief hoe lang dat duurde).
- **Logboek:** alles wat er gebeurt, met tijd. Ook hoe lang je elke knop vasthield.
- **Knoppen:** de COM-poort zelf kiezen, *Test opnieuw* en *Log wissen*.

## De spellen (`spel/mega_arcade_kids.py`)

Hoofdmenu met: **Sterrenjacht**, **Pong**, **Vier op een Rij** en **Space Invaders**.
Het venster schaalt mee (F11 = volledig scherm) en werkt met de controller **én** toetsenbord/muis tegelijk.

**Duidelijk voor kinderen:**
- Elk spel begint met een **"Zo speel je"-kaart**: het doel van het spel en per speler welke knop wat doet.
- Tijdens het spelen staat onderaan altijd een **knoppenbalk**. Een knop licht daar geel op als je hem
  indrukt, zo zie je meteen of de controller werkt.
- De kleuren van A/B/X/Y op het scherm staan bovenaan het spel in `BTN_STYLE`. Geef ze dezelfde
  kleur als de echte knoppen.

| Controller        | Toetsenbord             |
|-------------------|-------------------------|
| Richtingen        | Pijltjes of W A S D     |
| A                 | Spatie / Enter / 2      |
| B / Y / X         | 1 / 3 / 4               |
| Start             | P                       |
| Select            | M                       |
| —                 | Esc = pauze (tijdens het spelen) of terug naar het menu |

Overal hetzelfde:

| Waar                | Knoppen |
|---------------------|---------|
| Uitlegkaart         | **A** of **Start** = beginnen, **Select** = terug naar het menu |
| Tijdens het spelen  | **Start** = pauze (ook de ⏸-knop bovenaan) |
| Pauze               | **A** of **Start** = verder spelen, **B** of **Select** = menu |
| Eindscherm          | **A** of **Start** = opnieuw, **B** of **Select** = menu |

Per spel:

| Scherm          | Besturing |
|-----------------|-----------|
| Hoofdmenu       | Pijlen = spel kiezen, **A**/**Start** = spelen, **X**/**Select** = 1 of 2 spelers (of klik op een spel) |
| Sterrenjacht    | Pijlen = vliegen, **A** = ster vangen, **B** = turbo, **X** = naar het midden. Muis: slepen en klikken. Je tijd telt: snelste tijd = record |
| Pong            | Speler 1: omhoog/omlaag of de muis. Speler 2 (bij 2 spelers): **X** = omhoog, **Y** = omlaag. Anders speelt de computer |
| Vier op een Rij | Om de beurt: links/rechts = kolom, **A** = steen laten vallen. Of klikken met de muis |
| Space Invaders  | Links/rechts = bewegen, **A** = schieten (vasthouden = snelvuur). Golf na golf, steeds iets sneller; hoogste score = record |

Records worden bewaard in `spel/mega_arcade_records.json` (wordt vanzelf aangemaakt; verwijderen = records wissen).

De COM-poort wordt automatisch gezocht (Arduino-board); je kunt hem in de onderbalk ook zelf kiezen.
Gaat de USB-kabel even los, dan verbindt het spel vanzelf opnieuw zodra hij er weer in zit.
Rechtsboven staat **Controller** (groen) of **Toetsenbord** (oranje) als er geen controller gevonden is.

> Werk je met de `inputtest`-sketch (geen Start/Select)? Alles kan dan ook met A/B, de muis of P/M.

---

## Problemen oplossen

| Probleem | Oplossing |
|----------|-----------|
| `ArduinoBLE.h: No such file or directory` | `arduino-cli lib install ArduinoBLE` |
| `redefinition of 'setup()'` | Er staan meerdere `.ino`'s in één map — elke sketch in een eigen map |
| Rode kronkel onder `#include` in VS Code, maar bouwen lukt wel | Alleen de editor (IntelliSense); negeren of de Arduino-extensie installeren |
| Upload mislukt / poort bezet | Sluit serial monitor en spel; dubbelklik op de resetknop van de Nano en probeer opnieuw |
| Slave verbindt niet | Check in de serial monitor van de Slave of hij adverteert; beide Nano's dicht bij elkaar; reset de Master |
| Spel reageert niet op de controller | Kies de juiste COM-poort in het spel; check met de controller tester of er data binnenkomt |
| Een knop staat altijd "ingedrukt" en wordt "los" als je drukt | Arcadeknop zit op **NC** i.p.v. **NO**: draad verplaatsen naar het NO-lipje |
| Een knop doet niets | Check met de controller tester; draad op de juiste pin (zie schema) en de andere kant aan GND? |
| `No module named 'serial'` | `pip install pyserial` |

---

## Archief

In `archief/` staan eerdere versies, alleen om terug te kijken:
- `spel/spel_v1.py` → `spel_v4_responsive.py`: de stappen naar het huidige spel
  (v4 = responsive versie, daarna kwam `mega_arcade_kids.py`).
- `spel/mega_arcade_kids_backup_2026-12-07.py`: de kids-versie vóór de uitlegkaarten,
  knoppenbalk, pauze en records.
- `arduino/platformio.ini`: oude PlatformIO-config (het project gebruikt nu Arduino CLI).
