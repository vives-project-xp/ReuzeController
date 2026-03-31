#include <Arduino.h>
#include <BleGamepad.h>


#include <Arduino.h>
#include <BleGamepad.h>

BleGamepad bleGamepad("Giantcontroller", "FixitCrew");

// 10 IR sensors op GPIO 0-9
const int NUM_SENSORS = 10;
const int sensorPins[NUM_SENSORS] = {0,1,2,3,4,5,6,7,8,9};

bool lastState[NUM_SENSORS];
unsigned long lastDebounceTime[NUM_SENSORS];
const unsigned long debounceDelay = 50;

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < NUM_SENSORS; i++) {
    pinMode(sensorPins[i], INPUT_PULLUP);
    lastState[i] = HIGH;
    lastDebounceTime[i] = 0;
  }

  bleGamepad.begin();
  
  Serial.println("BLE SNES-achtige controller gestart!");
}

void loop() {
  if (!bleGamepad.isConnected()) {
    delay(10);
    return;
  }

  for (int i = 0; i < NUM_SENSORS; i++) {
    bool reading = digitalRead(sensorPins[i]);

    if (reading != lastState[i]) {
      lastDebounceTime[i] = millis();
    }

    if ((millis() - lastDebounceTime[i]) > debounceDelay) {
      if (reading == LOW) { // IR detecteert object
        bleGamepad.press(i + 1);
        Serial.print("Sensor ");
        Serial.print(i+1);
        Serial.println(" actief");
      } else {
        bleGamepad.release(i + 1);
      }
    }

    lastState[i] = reading;
  }

  delay(5);
}