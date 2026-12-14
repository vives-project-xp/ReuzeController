// =================================================================
// MEGA CONTROLLER - INPUTTEST NAAR PYTHON-SPELLETJE
//
// Protocol naar de PC (1 regel per sensorbeeld, vaste volgorde):
//   S <omlaag> <links> <omhoog> <rechts> <b> <a> <y> <x>
// 1 = geactiveerd (knop gedrukt / obstakel), 0 = los
// Wordt gestuurd bij elke verandering + elke 50 ms (20 Hz heartbeat)
// =================================================================

const int AANTAL_SENSOREN = 8;

// Pin -> knop (zelfde volgorde als SENSOR_NAMES in spel/mega_arcade_kids.py):
//   D2 = OMLAAG, D3 = LINKS, D4 = OMHOOG, D5 = RECHTS,
//   D6 = B,      D7 = A,     D8 = Y,      D9 = X
const int sensorPinnen[AANTAL_SENSOREN] = {2, 3, 4, 5, 6, 7, 8, 9};

// --- ANTI-DENDER (DEBOUNCE) INSTELLING ---
// Pas dit getal (in milliseconden) aan als je merkt dat een sensor te snel dubbel triggert.
// 50 ms is meestal een fijne startwaarde.
const unsigned long DEBOUNCE_DELAY = 50;
const unsigned long STATE_INTERVAL = 50;   // ms tussen status-updates (20 Hz)

// Interne variabelen om de timing per sensor bij te houden
int lastSensorState[AANTAL_SENSOREN]  = {HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH};
int stableSensorState[AANTAL_SENSOREN] = {HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH, HIGH};
unsigned long lastDebounceTime[AANTAL_SENSOREN] = {0, 0, 0, 0, 0, 0, 0, 0};

unsigned long lastTxTime = 0;
int lastSentState[AANTAL_SENSOREN] = {LOW, LOW, LOW, LOW, LOW, LOW, LOW, LOW}; // forceert eerste verzending

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < AANTAL_SENSOREN; i++) {
    pinMode(sensorPinnen[i], INPUT_PULLUP);
  }

  Serial.println("# Mega Controller verbonden (8 sensoren)");
}

// Verstuur het complete sensorbeeld als tekst: één '0' of '1' per sensor, vaste volgorde
void sendState() {
  Serial.print("S ");
  for (int i = 0; i < AANTAL_SENSOREN; i++) {
    Serial.print(stableSensorState[i] == LOW ? '1' : '0');
    Serial.print(' ');
    lastSentState[i] = stableSensorState[i];
  }
  Serial.println();
  lastTxTime = millis();
}

// Alleen iets nieuws om te sturen? (vermijdt onnodige traffic)
bool stateChanged() {
  for (int i = 0; i < AANTAL_SENSOREN; i++) {
    if (stableSensorState[i] != lastSentState[i]) return true;
  }
  return false;
}

void loop() {
  unsigned long currentMillis = millis();

  for (int i = 0; i < AANTAL_SENSOREN; i++) {
    int reading = digitalRead(sensorPinnen[i]);

    // Als de lezing verandert (door een trigger of ruis), herstart de timer
    if (reading != lastSensorState[i]) {
      lastDebounceTime[i] = currentMillis;
    }

    // Als de status langer stabiel is dan de ingestelde dender-tijd
    if ((currentMillis - lastDebounceTime[i]) > DEBOUNCE_DELAY) {
      if (reading != stableSensorState[i]) {
        stableSensorState[i] = reading;
      }
    }

    lastSensorState[i] = reading;
  }

  // Verstuur bij verandering of op de vaste heartbeat (zodat de PC
  // weet dat de verbinding nog levend is)
  if (stateChanged() || (currentMillis - lastTxTime) >= STATE_INTERVAL) {
    sendState();
  }
}