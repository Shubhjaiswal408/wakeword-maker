// Say "hey jarvis": the monitor shows it.   Microphone: INMP441 (or another I2S microphone).
//
//   INMP441 VDD -> 3V3     INMP441 GND and L/R -> GND
//   INMP441 SCK -> GPIO 4  INMP441 WS -> GPIO 5  INMP441 SD -> GPIO 6   (on the first ESP32: 26, 25, 33)

#include <stdio.h>
#include "sdkconfig.h"
#include "HeyJarvis_WakeWord.h"

#if CONFIG_IDF_TARGET_ESP32
static const int SCK = 26, WS = 25, SD = 33;  // GPIO 6 belongs to the flash chip there
#else
static const int SCK = 4, WS = 5, SD = 6;
#endif

static HeyJarvis_WakeWord wake;  // static: it is too large for the stack

extern "C" void app_main() {
  if (!wake.begin()) printf("Not enough memory\n");
  if (!wake.startMic(SCK, WS, SD)) printf("Microphone did not start, check the pins\n");
  printf("Say \"hey jarvis\"\n");
  for (int i = 0;; i++) {
    if (wake.heard()) {
      printf("Heard \"hey jarvis\"!\n");
      // your own code goes here
    }
    if (i % 200 == 0) printf("loudness %d   score %.1f (needs %.1f)   %lu us per 80 ms\n", wake.level(), wake.score(), wake.threshold(), (unsigned long)wake.stepMicros());
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}
