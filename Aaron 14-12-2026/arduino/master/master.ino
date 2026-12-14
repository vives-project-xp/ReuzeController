// =================================================================
// MEGA CONTROLLER - MASTER
// Board: Arduino Nano 33 BLE  (via USB aangesloten op de PC)
//
// WAT DOET DEZE SKETCH?
//   1. Leest de 8 knoppen die aan DEZE Nano hangen (richtingen + A/B/X/Y).
//   2. Zoekt via Bluetooth (BLE) naar de Slave-Nano en ontvangt daarvan
//      de 2 extra knoppen: Start en Select.
//   3. Stuurt de status van alle 10 knoppen naar de PC (USB / Serial).
//      Het Python-spel (spel/mega_arcade_kids.py) leest dit uit.
//
// SCHEMA:
//   [Slave: Start/Select] --BLE--> [MASTER: 8 knoppen] --USB--> [PC: spel]
//
// BEDRADING:
//   Elke knop zit tussen een pin en GND. We gebruiken de interne
//   pull-up weerstand (INPUT_PULLUP), dus:
//     knop los       -> pin leest HIGH -> we sturen '0'
//     knop ingedrukt -> pin leest LOW  -> we sturen '1'
//
// PROTOCOL NAAR DE PC (1 tekstregel, 115200 baud):
//   S <omlaag> <links> <omhoog> <rechts> <b> <a> <y> <x> <start> <select>
//   Voorbeeld (A en Start ingedrukt):  S 0 0 0 0 0 1 0 0 1 0
//   Regels die met '#' beginnen zijn statusmeldingen, geen knoppen.
//
// LET OP: de volgorde van de knoppen hieronder moet EXACT dezelfde zijn
// als SENSOR_NAMES in spel/mega_arcade_kids.py!
// =================================================================

#include <ArduinoBLE.h>   // Bluetooth Low Energy library (installeren: arduino-cli lib install ArduinoBLE)


// -----------------------------------------------------------------
// KNOPPEN: welke knop zit op welke pin?
// Wil je een knop op een andere pin? Verander dan alleen het getal hier.
// -----------------------------------------------------------------
const int PIN_OMLAAG = 2;   // D2 - pijl omlaag
const int PIN_LINKS  = 3;   // D3 - pijl links
const int PIN_OMHOOG = 4;   // D4 - pijl omhoog
const int PIN_RECHTS = 5;   // D5 - pijl rechts
const int PIN_BTN_B  = 6;   // D6 - knop B
const int PIN_BTN_A  = 7;   // D7 - knop A  (in het spel: kiezen / schieten)
const int PIN_BTN_Y  = 8;   // D8 - knop Y
const int PIN_BTN_X  = 9;   // D9 - knop X

const int AANTAL_LOKAAL = 8;   // aantal knoppen op de Master zelf

// Alle knoppen in één lijst, zodat we ze met een for-lus kunnen uitlezen.
// De VOLGORDE van deze lijst = de volgorde waarin ze naar de PC gaan.
//   index:  0         1          2           3           4          5          6          7
const int sensorPinnen[AANTAL_LOKAAL] = {
  PIN_OMLAAG, PIN_LINKS, PIN_OMHOOG, PIN_RECHTS, PIN_BTN_B, PIN_BTN_A, PIN_BTN_Y, PIN_BTN_X
};

// Namen alleen voor de leesbaarheid / debuggen (worden niet verstuurd).
const char* sensorNamen[AANTAL_LOKAAL] = {
  "OMLAAG", "LINKS", "OMHOOG", "RECHTS", "BTN_B", "BTN_A", "BTN_Y", "BTN_X"
};


// -----------------------------------------------------------------
// BLUETOOTH: moet exact hetzelfde zijn als in slave.ino
// -----------------------------------------------------------------
// UUID = een uniek "adres" voor onze dienst en ons datakanaal.
const char* deviceServiceUuid = "19B10000-E8F2-537E-4F6C-D104768A1214";   // de dienst (service)
const char* btnCharUuid       = "19B10001-E8F2-537E-4F6C-D104768A1214";   // het kanaal met de 2 knoppen
const char* SLAVE_NAAM        = "NanoController_Extra";                   // naam die de Slave uitzendt

// Index van de extra knoppen in remoteButtons[] hieronder
const int REMOTE_START  = 0;
const int REMOTE_SELECT = 1;


// -----------------------------------------------------------------
// TIMING
// -----------------------------------------------------------------
// Debounce: een knop "dendert" (stuitert) even als je hem indrukt, waardoor
// hij heel snel aan/uit/aan gaat. We accepteren een nieuwe stand pas als
// hij 50 ms stabiel is.
const unsigned long DEBOUNCE_DELAY = 50;   // ms

// Heartbeat: ook als er niets verandert sturen we elke 50 ms de status
// (= 20 keer per seconde), zodat de PC weet dat de controller nog leeft.
const unsigned long STATE_INTERVAL = 50;   // ms

// Elke 2 seconden meldt de Master of de Slave verbonden is
// ("# BLE status: verbonden" / "# BLE status: zoeken"). Handig voor de
// controller tester, die zo altijd de juiste status toont. Het spel negeert
// regels die met '#' beginnen.
const unsigned long BLE_STATUS_INTERVAL = 2000;   // ms


// -----------------------------------------------------------------
// VARIABELEN (de "toestand" van het programma)
// -----------------------------------------------------------------
// Per knop: wat we de vorige keer lazen, de stabiele (ontdenderde) stand,
// en wanneer de stand voor het laatst veranderde. HIGH = los.
int lastSensorState[AANTAL_LOKAAL]            = {HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH};
int stableSensorState[AANTAL_LOKAAL]          = {HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH};
unsigned long lastDebounceTime[AANTAL_LOKAAL] = {0, 0, 0, 0, 0, 0, 0, 0};

// Start en Select die via BLE van de Slave binnenkomen (0 = los, 1 = ingedrukt)
byte remoteButtons[2]  = {0, 0};

// Wat we het laatst naar de PC stuurden (om veranderingen te herkennen).
// 255 en LOW zijn bewust "onmogelijke" startwaarden, zodat de eerste keer
// altijd verstuurd wordt.
byte lastSentRemote[2]           = {255, 255};
int lastSentLocal[AANTAL_LOKAAL] = {LOW, LOW, LOW, LOW, LOW, LOW, LOW, LOW};

unsigned long lastTxTime = 0;         // tijdstip (millis) van de laatste verzending naar de PC
unsigned long lastBleStatusTime = 0;  // tijdstip van de laatste "# BLE status"-melding

BLEDevice peripheral;                 // de verbonden Slave (leeg als er geen verbinding is)
bool slaveVerbonden = false;          // onthoudt of we verbonden WAREN, om een verbreking te merken
BLECharacteristic btnCharacteristic;  // het datakanaal van de Slave met Start/Select


// =================================================================
// SETUP - draait 1 keer bij opstarten
// =================================================================
void setup() {
  Serial.begin(115200);   // USB-verbinding met de PC (moet gelijk zijn aan BAUD in Python)

  // Alle knop-pinnen als ingang met interne pull-up
  for (int i = 0; i < AANTAL_LOKAAL; i++) {
    pinMode(sensorPinnen[i], INPUT_PULLUP);
  }

  // Bluetooth opstarten. Lukt dat niet, dan stoppen we hier (oneindige lus).
  if (!BLE.begin()) {
    Serial.println("# FOUT: Kan BLE niet starten op Master!");
    while (1);
  }

  // Begin met zoeken naar apparaten die onze dienst (UUID) aanbieden
  // 'true' = elk gevonden bericht opnieuw melden. Zo blijft de Master de
  // Slave zien, ook als de eerste melding nog geen naam bevatte.
  Serial.println("# Mega Controller gestart. Zoeken naar BLE Slave...");
  BLE.scanForUuid(deviceServiceUuid, true);
}


// =================================================================
// sendState - stuurt 1 regel met alle 10 knoppen naar de PC
// Formaat: S <omlaag> <links> <omhoog> <rechts> <b> <a> <y> <x> <start> <select>
// =================================================================
void sendState() {
  Serial.print("S ");

  // 1. De 8 lokale knoppen (LOW = ingedrukt = '1')
  for (int i = 0; i < AANTAL_LOKAAL; i++) {
    Serial.print(stableSensorState[i] == LOW ? '1' : '0');
    Serial.print(' ');
    lastSentLocal[i] = stableSensorState[i];
  }

  // 2. De 2 extra knoppen van de Slave
  Serial.print(remoteButtons[REMOTE_START]);
  Serial.print(' ');
  Serial.print(remoteButtons[REMOTE_SELECT]);
  Serial.println();   // einde van de regel

  lastSentRemote[REMOTE_START]  = remoteButtons[REMOTE_START];
  lastSentRemote[REMOTE_SELECT] = remoteButtons[REMOTE_SELECT];
  lastTxTime = millis();
}


// =================================================================
// stateChanged - true als er sinds de laatste verzending een knop veranderd is
// =================================================================
bool stateChanged() {
  for (int i = 0; i < AANTAL_LOKAAL; i++) {
    if (stableSensorState[i] != lastSentLocal[i]) return true;
  }
  if (remoteButtons[REMOTE_START]  != lastSentRemote[REMOTE_START] ||
      remoteButtons[REMOTE_SELECT] != lastSentRemote[REMOTE_SELECT]) {
    return true;
  }
  return false;
}


// =================================================================
// leesLokaleKnoppen - leest de 8 knoppen van de Master, met debounce
// =================================================================
void leesLokaleKnoppen() {
  unsigned long currentMillis = millis();
  for (int i = 0; i < AANTAL_LOKAAL; i++) {
    int reading = digitalRead(sensorPinnen[i]);   // HIGH = los, LOW = ingedrukt

    // Stand anders dan vorige keer? Start de debounce-timer opnieuw.
    if (reading != lastSensorState[i]) {
      lastDebounceTime[i] = currentMillis;
    }

    // Is de stand al lang genoeg (DEBOUNCE_DELAY) hetzelfde? Dan is hij echt.
    if ((currentMillis - lastDebounceTime[i]) > DEBOUNCE_DELAY) {
      stableSensorState[i] = reading;
    }
    lastSensorState[i] = reading;
  }
}


// =================================================================
// pcBijwerken - knoppen lezen en (indien nodig) naar de PC sturen.
// Wordt ook TUSSEN de trage Bluetooth-stappen aangeroepen (verbinden
// en diensten opvragen duren elk soms een seconde). Zo blijven de 8
// hoofdknoppen zo goed mogelijk werken terwijl de Slave verbindt.
// =================================================================
void pcBijwerken() {
  leesLokaleKnoppen();
  if (stateChanged() || (millis() - lastTxTime) >= STATE_INTERVAL) {
    sendState();
  }
}


// =================================================================
// checkBleConnection - zorgt voor de verbinding met de Slave
//   - Niet verbonden?  -> zoek de Slave en maak verbinding.
//   - Wel verbonden?   -> lees nieuwe Start/Select-waarden uit.
// =================================================================
void checkBleConnection() {

  // ---- A. NIET VERBONDEN: zoeken en verbinden ----
  if (!peripheral || !peripheral.connected()) {
    // Verbinding weg? Zet Start/Select op 0, anders blijven ze "hangen"
    // als ze net ingedrukt waren toen de verbinding wegviel.
    remoteButtons[REMOTE_START]  = 0;
    remoteButtons[REMOTE_SELECT] = 0;

    // Waren we net nog verbonden? Dan is de verbinding zojuist weggevallen.
    // Het zoeken stond uit (stopScan bij het verbinden), dus we moeten het
    // hier OPNIEUW starten. Anders vindt de Master de Slave nooit meer terug.
    if (slaveVerbonden) {
      slaveVerbonden = false;
      Serial.println("# BLE Slave verbroken. Opnieuw zoeken...");
      BLE.scanForUuid(deviceServiceUuid, true);
    }

    // Heeft de scan iets gevonden? En is het onze Slave (juiste naam)?
    BLEDevice found = BLE.available();
    if (found && found.localName() == SLAVE_NAAM) {
      BLE.stopScan();   // stoppen met zoeken tijdens het verbinden
      pcBijwerken();    // PC nog snel de laatste stand geven (connect blokkeert even)

      if (found.connect()) {
        pcBijwerken();
        // Vraag op welke diensten/kanalen de Slave heeft
        if (found.discoverAttributes()) {
          pcBijwerken();
          btnCharacteristic = found.characteristic(btnCharUuid);

          // "Subscribe" = de Slave stuurt ons automatisch een bericht
          // (notify) zodra Start of Select verandert.
          if (btnCharacteristic && btnCharacteristic.canSubscribe()) {
            btnCharacteristic.subscribe();

            // Huidige stand meteen 1 keer ophalen (voor als Start/Select
            // al ingedrukt is op het moment van verbinden).
            byte data[2] = {0, 0};
            if (btnCharacteristic.readValue(data, 2) == 2) {
              remoteButtons[REMOTE_START]  = data[0] ? 1 : 0;
              remoteButtons[REMOTE_SELECT] = data[1] ? 1 : 0;
            }

            peripheral = found;
            slaveVerbonden = true;
            Serial.println("# BLE Slave verbonden!");
            return;
          }
        }
        // Iets ging mis -> verbinding weer verbreken
        found.disconnect();
      }
      // Verbinden mislukt -> opnieuw beginnen met zoeken
      BLE.scanForUuid(deviceServiceUuid, true);
    }
    return;
  }

  // ---- B. WEL VERBONDEN: nieuwe waarden van de Slave uitlezen ----
  // valueUpdated() is true als de Slave iets nieuws gestuurd heeft.
  if (btnCharacteristic && btnCharacteristic.valueUpdated()) {
    byte data[2] = {0, 0};
    // Alleen gebruiken als er echt 2 bytes gelezen zijn: [start, select].
    // (Anders zouden er willekeurige waarden naar de PC gaan.)
    if (btnCharacteristic.readValue(data, 2) == 2) {
      remoteButtons[REMOTE_START]  = data[0] ? 1 : 0;
      remoteButtons[REMOTE_SELECT] = data[1] ? 1 : 0;
    }
  }
}


// =================================================================
// LOOP - draait de hele tijd opnieuw, zo snel als het kan
// =================================================================
void loop() {
  unsigned long currentMillis = millis();   // aantal ms sinds het opstarten

  // 1. BLE-verbinding bijhouden en Start/Select van de Slave ophalen
  checkBleConnection();

  // 2. De 8 lokale knoppen uitlezen (met debounce) en naar de PC sturen:
  //    meteen bij een verandering, en anders elke 50 ms
  pcBijwerken();

  // 3. Af en toe de Bluetooth-status melden (voor de controller tester)
  if (currentMillis - lastBleStatusTime >= BLE_STATUS_INTERVAL) {
    lastBleStatusTime = currentMillis;
    Serial.println(slaveVerbonden ? "# BLE status: verbonden" : "# BLE status: zoeken");
  }
}
