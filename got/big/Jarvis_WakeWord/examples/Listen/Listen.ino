// Say "jarvis": the Serial Monitor (115200 baud) shows it and the LED blinks.
// Board: ESP32S3 Dev Module.   Microphone: INMP441 (or another I2S microphone).
//
//   INMP441 VDD -> 3V3     INMP441 GND and L/R -> GND
//   INMP441 SCK -> GPIO 4  INMP441 WS -> GPIO 5  INMP441 SD -> GPIO 6

#include <Jarvis_WakeWord.h>

const int MIC_SCK = 4, MIC_WS = 5, MIC_SD = 6;
const int LED = 2;  // any free pin

Jarvis_WakeWord wake;

void setup() {
  Serial.begin(115200);
  pinMode(LED, OUTPUT);
  if (!wake.begin()) Serial.println("Not enough memory");
  if (!wake.startMic(MIC_SCK, MIC_WS, MIC_SD)) Serial.println("Microphone did not start, check the pins");
  Serial.println("Say \"jarvis\"");
}

void loop() {
  if (wake.heard()) {
    Serial.println("Heard \"jarvis\"!");
    digitalWrite(LED, HIGH); delay(300); digitalWrite(LED, LOW);
    // your own code goes here
  }
  static uint32_t last;
  if (millis() - last > 2000) {  // helps while testing: "loudness" must jump when you speak
    last = millis();
    Serial.printf("loudness %d   score %.1f (needs %.1f)   %lu us per 80 ms\n", wake.level(), wake.score(), wake.threshold(), (unsigned long)wake.stepMicros());
  }
  delay(10);
}
