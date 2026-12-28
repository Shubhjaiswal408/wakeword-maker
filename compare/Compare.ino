// Two "Jarvis" models listen to the same INMP441 microphone at the same time:
// ours (Jarvis_WakeWord) and Espressif's WakeNet 9 (wn9_jarvis_tts).  SCK 4, WS 5, SD 6.
#include <Jarvis_WakeWord.h>
#include <ESP_I2S.h>
#include "freertos/stream_buffer.h"
extern "C" {
#include "esp_wn_iface.h"
#include "esp_wn_models.h"
#include "model_path.h"
}
#ifdef SDTEST
#define OUT Serial
#include "sdread.h"
#else
static HWCDC OUT;                         // the ESP32-S3 USB port
#endif
const int MIC_SCK = 4, MIC_WS = 5, MIC_SD = 6;
const float GAIN = 4;                      // the same loudness for both models

static Jarvis_WakeWord ours;
static const esp_wn_iface_t *wn; static model_iface_data_t *wnd; static int chunk;
static StreamBufferHandle_t bufOurs, bufEsp;
static volatile uint32_t hitOurs, hitEsp, lost, fedOurs, fedEsp; static volatile int level;

static size_t readAll(StreamBufferHandle_t b, void *p, size_t n) {
  size_t k = 0; while (k < n) k += xStreamBufferReceive(b, (char *)p + k, n - k, portMAX_DELAY); return k;
}
static void taskOurs(void *) {
  static int16_t x[320];
  for (;;) { readAll(bufOurs, x, sizeof(x)); if (ours.feed(x, 320)) { ours.heard(); hitOurs = hitOurs + 1; } fedOurs = fedOurs + 320; }
}
static void taskEsp(void *) {
  int16_t *x = (int16_t *)heap_caps_aligned_alloc(16, chunk * 2, MALLOC_CAP_INTERNAL);
  volatile float f = chunk; f = f * 1.5f;  // switches the float unit on for this task (the emulator needs it)
  for (;;) { readAll(bufEsp, x, chunk * 2); if (wn->detect(wnd, x) == WAKENET_DETECTED) hitEsp = hitEsp + 1; fedEsp = fedEsp + chunk; }
}
static void taskMic(void *) {
  static I2SClass i2s; static int32_t raw[160]; static int16_t pcm[160]; float in = 0, out = 0; int peak = 0, n10 = 0;
  i2s.setPins(MIC_SCK, MIC_WS, -1, MIC_SD);
  if (!i2s.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) { OUT.println("Microphone did not start"); vTaskDelete(nullptr); }
  for (;;) {
    size_t n = i2s.readBytes((char *)raw, sizeof(raw)) / 4; if (!n) { delay(2); continue; }
    for (size_t i = 0; i < n; i++) {
      float x = raw[i] * (1.0f / 65536); out = x - in + 0.995f * out; in = x;
      pcm[i] = (int16_t)constrain(out * GAIN, -32767.0f, 32767.0f); peak = max(peak, abs((int)pcm[i]));
    }
    if (++n10 >= 200) { level = peak; peak = 0; n10 = 0; }   // loudest value of the last 2 seconds
    if (xStreamBufferSend(bufOurs, pcm, n * 2, 0) != n * 2) lost = lost + 1;
    if (xStreamBufferSend(bufEsp, pcm, n * 2, 0) != n * 2) lost = lost + 1;
  }
}
static bool start() {
  if (!ours.begin()) { OUT.println("ERR our model"); return false; }
  srmodel_list_t *m = esp_srmodel_init("model"); if (!m) { OUT.println("ERR model partition"); return false; }
  char *name = esp_srmodel_filter(m, "wn9_jarvis_tts", NULL); if (!name) { OUT.println("ERR no Espressif model"); return false; }
  wn = esp_wn_handle_from_name(name); wnd = wn->create(name, DET_MODE_90); if (!wnd) { OUT.println("ERR Espressif model"); return false; }
  chunk = wn->get_samp_chunksize(wnd);
  bufOurs = xStreamBufferCreate(16000, 1); bufEsp = xStreamBufferCreate(16000, 1);
  if (!bufOurs || !bufEsp) { OUT.println("ERR memory"); return false; }
  xTaskCreatePinnedToCore(taskOurs, "ours", 6144, nullptr, 3, nullptr, 0);
  xTaskCreatePinnedToCore(taskEsp, "esp", 8192, nullptr, 3, nullptr, 1);
  return true;
}
#ifndef SDTEST
void setup() {
  OUT.begin(115200); delay(1500);
  if (!start()) return;
  xTaskCreatePinnedToCore(taskMic, "mic", 4096, nullptr, 10, nullptr, 1);
  OUT.println("READY. Say \"Jarvis\". OURS = our model, ESP = Espressif WakeNet 9.");
}
void loop() {                              // both answers within 1.5 seconds count as one round
  static uint32_t a, b, round_, t0, last; static bool open_;
  uint32_t now = millis();
  if (!bufOurs) { delay(1000); return; }
  if (!open_ && (hitOurs != a || hitEsp != b)) { open_ = true; t0 = now; }
  if (open_ && now - t0 > 1500) {
    bool x = hitOurs != a, y = hitEsp != b; a = hitOurs; b = hitEsp; open_ = false; round_++;
    OUT.printf("#%lu   OURS: %s   ESP: %s      total OURS %lu, ESP %lu\n", (unsigned long)round_, x ? "HEARD" : "-----", y ? "HEARD" : "-----", (unsigned long)a, (unsigned long)b);
  }
  if (now - last > 10000) { last = now; OUT.printf("   (loudness %d, lost audio %lu)\n", level, (unsigned long)lost); }
  delay(10);
}
#else
void setup() {
  OUT.begin(115200); xt_set_exception_handler(0, illegal); if (!sdStart()) { OUT.println("ERR sd"); return; }
  if (!start()) return;
  OUT.printf("HEAP %u PSRAM %u chunk %d\n", (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getFreePsram(), chunk);
  int nseg = val("NSEG").toInt(); static int16_t pcm[512]; uint32_t sent = 0;
  for (int s = 0; s < nseg; s++) {
    Seg g; readAt(1, s * 8, &g, 8); uint32_t a = hitOurs, b = hitEsp;
    for (uint32_t p = 0; p + 512 <= g.n; p += 512) { readAt(g.sector, p * 2, pcm, 1024); xStreamBufferSend(bufOurs, pcm, 1024, portMAX_DELAY); xStreamBufferSend(bufEsp, pcm, 1024, portMAX_DELAY); sent += 512; }
    while (fedOurs + 320 <= sent || fedEsp + chunk <= sent) delay(2);
    OUT.printf("S %d %lu %lu\n", s, (unsigned long)(hitOurs - a), (unsigned long)(hitEsp - b));
  }
  OUT.printf("DONE ours=%lu esp=%lu us=%lu\n", (unsigned long)hitOurs, (unsigned long)hitEsp, (unsigned long)ours.stepMicros());
}
void loop() { delay(1000); }
#endif
