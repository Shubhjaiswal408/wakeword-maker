// Say "jarvis": the monitor shows it.   Microphone: INMP441 (or another I2S microphone).
//
//   INMP441 VDD -> 3V3     INMP441 GND and L/R -> GND
//   INMP441 SCK -> GPIO 4  INMP441 WS -> GPIO 5  INMP441 SD -> GPIO 6

#include <stdio.h>
#include "Jarvis_WakeWord.h"

static Jarvis_WakeWord wake;  // static: it is too large for the stack

extern "C" void app_main() {
  if (!wake.begin()) printf("Not enough memory\n");
  if (!wake.startMic(4, 5, 6)) printf("Microphone did not start, check the pins\n");  // SCK, WS, SD
  printf("Say \"jarvis\"\n");
  for (int i = 0;; i++) {
    if (wake.heard()) {
      printf("Heard \"jarvis\"!\n");
      // your own code goes here
    }
    if (i % 200 == 0) printf("loudness %d   score %.1f (needs %.1f)   %lu us per 80 ms\n", wake.level(), wake.score(), wake.threshold(), (unsigned long)wake.stepMicros());
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}
