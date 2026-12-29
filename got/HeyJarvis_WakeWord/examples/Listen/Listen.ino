// Say "hey jarvis": the Serial Monitor (115200 baud) shows it and the LED blinks.
// Board: ESP32, S2, S3, C3, C5, C6, P4 or RP2350.   Microphone: INMP441 (or another I2S microphone).
//
//   INMP441 VDD -> 3V3     INMP441 GND and L/R -> GND
//   INMP441 SCK -> GPIO 4  INMP441 WS -> GPIO 5  INMP441 SD -> GPIO 6   (on the first ESP32: 26, 25, 33)

#include <HeyJarvis_WakeWord.h>

#if CONFIG_IDF_TARGET_ESP32
const int MIC_SCK = 26, MIC_WS = 25, MIC_SD = 33;  // GPIO 6 belongs to the flash chip there
#else
const int MIC_SCK = 4, MIC_WS = 5, MIC_SD = 6;
#endif
const int LED = 2;  // any free pin

HeyJarvis_WakeWord wake;

void setup() {
  Serial.begin(115200);
  pinMode(LED, OUTPUT);
  if (!wake.begin()) Serial.println("Not enough memory");
  if (!wake.startMic(MIC_SCK, MIC_WS, MIC_SD)) Serial.println("Microphone did not start, check the pins");
  Serial.println("Say \"hey jarvis\"");
}

void loop() {
  if (wake.heard()) {
    Serial.println("Heard \"hey jarvis\"!");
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
