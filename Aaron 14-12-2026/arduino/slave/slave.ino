// =================================================================
// MEGA CONTROLLER - SLAVE
// Board: Arduino Nano 33 BLE  (draadloos, heeft alleen stroom nodig)
//
// WAT DOET DEZE SKETCH?
//   1. Leest 2 extra knoppen: Start en Select.
//   2. Zendt zichzelf uit via Bluetooth (BLE) onder de naam
//      "NanoController_Extra", zodat de Master hem kan vinden.
//   3. Zodra de Master verbonden is: bij elke verandering van Start of
//      Select stuurt hij de nieuwe stand naar de Master.
//      De Master geeft dit dan door aan de PC.
//
// SCHEMA:
//   [SLAVE: Start/Select] --BLE--> [Master: 8 knoppen] --USB--> [PC: spel]
//
// BEDRADING:
//   Elke knop tussen de pin en GND (interne pull-up, geen weerstand nodig).
//     knop los       -> HIGH -> we sturen 0
//     knop ingedrukt -> LOW  -> we sturen 1
//
// DATA NAAR DE MASTER (via BLE): 2 bytes
//   byte 0 = Start   (0 of 1)
//   byte 1 = Select  (0 of 1)
// =================================================================

#include <ArduinoBLE.h>   // Bluetooth Low Energy library (installeren: arduino-cli lib install ArduinoBLE)


// -----------------------------------------------------------------
// KNOPPEN: welke knop zit op welke pin?
// Wil je een knop op een andere pin? Verander dan alleen het getal hier.
// -----------------------------------------------------------------
const int PIN_START  = 2;   // D2 - knop Start
const int PIN_SELECT = 3;   // D3 - knop Select

const int AANTAL_EXTRA = 2;   // aantal knoppen op de Slave

// Index in de lijsten hieronder (en in de 2 bytes die we versturen)
const int KNOP_START  = 0;
const int KNOP_SELECT = 1;

// Alle knoppen in één lijst, zodat we ze met een for-lus kunnen uitlezen.
const int sensorPinnen[AANTAL_EXTRA] = { PIN_START, PIN_SELECT };


// -----------------------------------------------------------------
// BLUETOOTH: moet exact hetzelfde zijn als in master.ino
// -----------------------------------------------------------------
// UUID = een uniek "adres" voor onze dienst en ons datakanaal.
const char* deviceServiceUuid = "19B10000-E8F2-537E-4F6C-D104768A1214";   // de dienst (service)
const char* btnCharUuid       = "19B10001-E8F2-537E-4F6C-D104768A1214";   // het kanaal met de 2 knoppen
const char* SLAVE_NAAM        = "NanoController_Extra";                   // de Master zoekt op deze naam

// De "service" is als een map, de "characteristic" is een bestand daarin
// met onze data (2 bytes).
//   BLERead   = de Master mag de waarde opvragen
//   BLENotify = de Master krijgt automatisch bericht als de waarde verandert
BLEService controllerService(deviceServiceUuid);
BLECharacteristic btnCharacteristic(btnCharUuid, BLERead | BLENotify, 2);


// -----------------------------------------------------------------
// TIMING
// -----------------------------------------------------------------
// Debounce: een knop "dendert" (stuitert) even bij het indrukken.
// We accepteren een nieuwe stand pas als hij 50 ms stabiel is.
const unsigned long DEBOUNCE_DELAY = 50;   // ms


// -----------------------------------------------------------------
// VARIABELEN
// -----------------------------------------------------------------
// Per knop: vorige meting, stabiele (ontdenderde) stand, tijd van laatste wijziging.
int lastSensorState[AANTAL_EXTRA]            = {HIGH, HIGH};
int stableSensorState[AANTAL_EXTRA]          = {HIGH, HIGH};
unsigned long lastDebounceTime[AANTAL_EXTRA] = {0, 0};

// Wat we het laatst naar de Master stuurden. 255 is een "onmogelijke" waarde,
// zodat de eerste meting na het verbinden altijd verstuurd wordt.
byte lastSentBytes[2] = {255, 255};


// =================================================================
// SETUP - draait 1 keer bij opstarten
// =================================================================
void setup() {
  Serial.begin(115200);   // alleen voor debug-meldingen (serial monitor)

  // Knop-pinnen als ingang met interne pull-up
  for (int i = 0; i < AANTAL_EXTRA; i++) {
    pinMode(sensorPinnen[i], INPUT_PULLUP);
  }

  // Bluetooth opstarten. Lukt dat niet, dan stoppen we hier.
  if (!BLE.begin()) {
    Serial.println("# FOUT: Kan BLE niet starten op Slave!");
    while (1);
  }

  // Onze BLE-dienst opbouwen: naam, dienst en kanaal registreren
  BLE.setLocalName(SLAVE_NAAM);
  BLE.setAdvertisedService(controllerService);
  controllerService.addCharacteristic(btnCharacteristic);
  BLE.addService(controllerService);

  // Startwaarde: beide knoppen los
  byte initData[2] = {0, 0};
  btnCharacteristic.writeValue(initData, 2);

  // "Advertise" = uitzenden dat we er zijn, zodat de Master ons kan vinden
  BLE.advertise();
  Serial.println("# Slave adverteert via BLE (wacht op Master)...");
}


// =================================================================
// leesKnoppen - Start en Select uitlezen, met debounce.
// Dit gebeurt ALTIJD, ook zonder verbinding. Zo klopt de stand meteen
// zodra de Master (opnieuw) verbindt, en stuurt de Slave nooit een oude
// "ingedrukt" door van vóór de verbreking.
// =================================================================
void leesKnoppen() {
  unsigned long currentMillis = millis();
  for (int i = 0; i < AANTAL_EXTRA; i++) {
    int reading = digitalRead(sensorPinnen[i]);   // HIGH = los, LOW = ingedrukt

    // Stand anders dan vorige keer? Debounce-timer opnieuw starten.
    if (reading != lastSensorState[i]) {
      lastDebounceTime[i] = currentMillis;
    }

    // Lang genoeg stabiel? Dan is het een echte verandering.
    if ((currentMillis - lastDebounceTime[i]) > DEBOUNCE_DELAY) {
      stableSensorState[i] = reading;
    }
    lastSensorState[i] = reading;
  }
}


// =================================================================
// LOOP - draait de hele tijd opnieuw
// =================================================================
void loop() {
  // Ook zonder verbinding de knoppen blijven volgen
  leesKnoppen();

  // Is er een Master ("central") met ons verbonden?
  BLEDevice central = BLE.central();

  if (central) {
    Serial.print("# Verbonden met Master: ");
    Serial.println(central.address());

    // Bij elke nieuwe verbinding de huidige stand meteen opnieuw versturen
    lastSentBytes[KNOP_START]  = 255;
    lastSentBytes[KNOP_SELECT] = 255;

    // Zolang de verbinding bestaat: knoppen lezen en wijzigingen versturen
    while (central.connected()) {
      // 1. Start en Select uitlezen, met debounce
      leesKnoppen();

      // 2. Omzetten naar 0/1 (LOW = ingedrukt = 1)
      byte currentBytes[2];
      currentBytes[KNOP_START]  = (stableSensorState[KNOP_START]  == LOW) ? 1 : 0;
      currentBytes[KNOP_SELECT] = (stableSensorState[KNOP_SELECT] == LOW) ? 1 : 0;

      // 3. Alleen versturen als er iets veranderd is (spaart Bluetooth-verkeer).
      //    writeValue() stuurt automatisch een notify naar de Master.
      if (currentBytes[KNOP_START]  != lastSentBytes[KNOP_START] ||
          currentBytes[KNOP_SELECT] != lastSentBytes[KNOP_SELECT]) {
        btnCharacteristic.writeValue(currentBytes, 2);
        lastSentBytes[KNOP_START]  = currentBytes[KNOP_START];
        lastSentBytes[KNOP_SELECT] = currentBytes[KNOP_SELECT];
      }
    }

    // Uit de while-lus = verbinding weg. loop() begint opnieuw en wacht
    // tot de Master weer verbindt (de Slave blijft uitzenden).
    Serial.println("# Verbinding met Master verbroken.");
  }
}
