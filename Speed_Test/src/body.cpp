#include <Arduino.h>
// Speed test: how long one 80 ms step of the wake word engine takes on this ESP32-S3, and what its parts cost. No microphone needed.
#include "esp_heap_caps.h"
#include "old/ww_engine.h"
#include "now/ww_engine.h"
#include "micro.h"
#include "pcm.h"
static const int kSteps = 60;
static uint32_t took[kSteps]; static float score[kSteps];

template <class E> static void time(E &e, const char *name, bool print) {
  e.reset(); memset(wnow::P_, 0, sizeof(wnow::P_)); uint64_t sum = 0; uint32_t low = ~0u, high = 0;
  for (int i = 0; i < kSteps; i++) { uint32_t t = ESP.getCycleCount(); score[i] = e.step(PCM + i * 1280); took[i] = ESP.getCycleCount() - t; sum += took[i]; low = min(low, took[i]); high = max(high, took[i]); delay(1); }
  const float mhz = getCpuFrequencyMhz(); const float ms = sum / kSteps / mhz / 1000;
  Serial.printf("E %s: %.2f ms per 80 ms = %.1f %% of a core (shortest %.2f, longest %.2f)\n", name, ms, ms / .8f, low / mhz / 1000, high / mhz / 1000);
  if (print) { Serial.printf("S %s", name); for (int i = 0; i < kSteps; i++) Serial.printf(" %.3f", score[i]); Serial.println(); }
}
static void parts(const char *name) {
  static const char *what[3] = {"all", "mul", "sum"};
  for (int k = 0; k < 3; k++) { Serial.printf("P %s %s", name, what[k]); for (int i = 0; i < 23; i++) Serial.printf(" %u", (unsigned)(wnow::P_[k][i] / kSteps)); Serial.println(); }
}
void setup() { Serial.begin(115200); delay(3000); }
void loop() {
  static int run = 0; Serial.printf("\n=== RUN %d === chip rev %d, %u MHz, flash %u MB %u MHz mode %d, free %u, largest %u, PSRAM %u\n", ++run, ESP.getChipRevision(), (unsigned)getCpuFrequencyMhz(), (unsigned)(ESP.getFlashChipSize() >> 20), (unsigned)(ESP.getFlashChipSpeed() / 1000000), (int)ESP.getFlashChipMode(), (unsigned)ESP.getFreeHeap(), (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT), (unsigned)ESP.getPsramSize());
  microInstructions();
  microFlash((const uint8_t *)wnow::w8_, "flash");
  if (ESP.getPsramSize()) { uint8_t *p = (uint8_t *)heap_caps_aligned_alloc(64, 200000, MALLOC_CAP_SPIRAM); if (p) { memset(p, 1, 200000); microFlash(p, "PSRAM"); heap_caps_free(p); } }
  { wold::Engine e; if (e.begin()) { time(e, "first engine", run == 1); e.end(); } }
  wnow::Engine e;
  if (e.begin()) {
    time(e, "engine of today", run == 1); parts("today");
    const int8_t *w8 = wnow::w8_; const int16_t *w16 = wnow::w16_; const int32_t *w32 = wnow::w32_;
    for (int k = 0; k < 2; k++) {               // the same with all the weights in fast memory: what is left is pure calculation
      if (k && !ESP.getPsramSize()) break;
      const uint32_t cap = k ? MALLOC_CAP_SPIRAM : MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
      e.end();                                  // the big blocks first
      void *a = heap_caps_aligned_alloc(16, wnow::kBytes[0], cap), *b = heap_caps_aligned_alloc(16, wnow::kBytes[1], cap); if (!e.begin()) { heap_caps_free(b); b = nullptr; if (!e.begin()) { Serial.println("M no room"); heap_caps_free(a); break; } }
      void *c = heap_caps_aligned_alloc(16, wnow::kBytes[2], cap);
      Serial.printf("M room for the weights in %s: %d %d %d of %u %u %u\n", k ? "PSRAM" : "fast memory", !!a, !!b, !!c, (unsigned)wnow::kBytes[0], (unsigned)wnow::kBytes[1], (unsigned)wnow::kBytes[2]);
      if (a) { memcpy(a, w8, wnow::kBytes[0]); wnow::w8_ = (const int8_t *)a; }
      if (b) { memcpy(b, w16, wnow::kBytes[1]); wnow::w16_ = (const int16_t *)b; }
      if (c) { memcpy(c, w32, wnow::kBytes[2]); wnow::w32_ = (const int32_t *)c; }
      time(e, k ? "weights in PSRAM" : "weights in fast memory", false); parts(k ? "psram" : "fast");
      wnow::w8_ = w8; wnow::w16_ = w16; wnow::w32_ = w32; heap_caps_free(a); heap_caps_free(b); heap_caps_free(c);
    }
    e.end();
  }
  Serial.flush(); microPreload((const uint8_t *)wnow::w8_);
  Serial.flush(); microAutoload((const uint8_t *)wnow::w8_);
  Serial.println("=== DONE ==="); delay(8000);
}
