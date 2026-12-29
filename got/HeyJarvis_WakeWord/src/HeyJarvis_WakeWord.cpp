#include "HeyJarvis_WakeWord.h"
#include "ww_limits.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

// The microphone: ESP32 family in the Arduino IDE, ESP32 family in ESP-IDF, RP2350 and RP2040 in the Arduino IDE. 32-bit samples, 16 kHz, left channel.
// On every other board there is no startMic(): give your own audio to feed().
#if defined(ESP_PLATFORM)
#include "esp_timer.h"
static inline uint32_t microsNow() { return (uint32_t)esp_timer_get_time(); }
#elif defined(ARDUINO)
static inline uint32_t microsNow() { return micros(); }
#else
static inline uint32_t microsNow() { return 0; }
#endif
#if defined(ESP_PLATFORM) && defined(ARDUINO)
#include <ESP_I2S.h>
namespace {
struct Mic {
  I2SClass i2s;
  bool begin(int bclk, int ws, int sd) {
    i2s.setPins(bclk, ws, -1, sd);
    return i2s.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
  }
  size_t read(int32_t *to, size_t n) { return i2s.readBytes((char *)to, n * 4) / 4; }
  void end() { i2s.end(); }
};
}  // namespace
#elif defined(ESP_PLATFORM)
#include "driver/i2s_std.h"
namespace {
struct Mic {
  i2s_chan_handle_t rx = nullptr;
  bool begin(int bclk, int ws, int sd) {
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_AUTO, I2S_ROLE_MASTER);
    if (i2s_new_channel(&chan, nullptr, &rx) != ESP_OK) return false;
    i2s_std_config_t cfg = {};
    cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(16000);
    cfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
    cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
    cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
    cfg.gpio_cfg.bclk = (gpio_num_t)bclk;
    cfg.gpio_cfg.ws = (gpio_num_t)ws;
    cfg.gpio_cfg.dout = I2S_GPIO_UNUSED;
    cfg.gpio_cfg.din = (gpio_num_t)sd;
    if (i2s_channel_init_std_mode(rx, &cfg) == ESP_OK && i2s_channel_enable(rx) == ESP_OK) return true;
    i2s_del_channel(rx);
    return false;
  }
  size_t read(int32_t *to, size_t n) {
    size_t got = 0;
    i2s_channel_read(rx, to, n * 4, &got, 1000);
    return got / 4;
  }
  void end() { i2s_channel_disable(rx); i2s_del_channel(rx); }
};
}  // namespace
#elif defined(ARDUINO_ARCH_RP2040)
#include <I2S.h>
namespace {
struct Mic {
  I2S i2s{INPUT};
  bool begin(int bclk, int ws, int sd) {       // WS must be the pin next to SCK
    if (ws != bclk + 1 && ws != bclk - 1) return false;
    if (ws < bclk) i2s.swapClocks();
    i2s.setBCLK(ws < bclk ? ws : bclk); i2s.setDATA(sd); i2s.setBitsPerSample(32); i2s.setBuffers(16, 512);  // room for a quarter of a second
    return i2s.begin(16000);
  }
  size_t read(int32_t *to, size_t n) {         // only what is already there
    size_t k = 0; int32_t right;
    while (k < n && i2s.available() >= 8) i2s.read32(&to[k++], &right);
    return k;
  }
  void end() { i2s.end(); }
};
}  // namespace
#endif

bool HeyJarvis_WakeWord::begin() {
  if (!ready_) { setSensitivity(NORMAL); ready_ = engine_.begin(); }
  return ready_;
}

void HeyJarvis_WakeWord::setSensitivity(Sensitivity s) { threshold_ = ww_limits[s]; }

bool HeyJarvis_WakeWord::heard() {
#if defined(ARDUINO_ARCH_RP2040)
  if (mic_) listen();                          // no background task on this chip: the work is done here
#endif
  if (!heard_) return false;
  heard_ = false;
  return true;
}

bool HeyJarvis_WakeWord::feed(const int16_t *samples, size_t count) {
  if (!ready_) return false;
  bool hit = false;
  while (count) {
    size_t n = WW_NS::Engine::kStep - fill_;
    if (n > count) n = count;
    memcpy(buf_ + fill_, samples, n * sizeof(int16_t));
    fill_ += n; samples += n; count -= n;
    if (fill_ < (size_t)WW_NS::Engine::kStep) break;
    fill_ = 0;
    int peak = 0;
    for (int16_t v : buf_) if (abs((int)v) > peak) peak = abs((int)v);
    level_ = peak;
    const uint32_t t = microsNow();
    score_ = engine_.step(buf_);
    stepUs_ = microsNow() - t;
    if (hold_) hold_ = hold_ - 1;
    else if (score_ >= threshold_) { hit = true; heard_ = true; hold_ = 25; }  // wait 2 seconds before the next one
  }
  return hit;
}

#if defined(ESP_PLATFORM)
bool HeyJarvis_WakeWord::startMic(int bclk, int ws, int sd, int core) {
  if (!ready_ || task_) return ready_ && task_;
  Mic *mic = new Mic();
  if (!mic->begin(bclk, ws, sd)) { delete mic; return false; }
  mic_ = mic; run_ = true;
  if (core >= portNUM_PROCESSORS) core = 0;
  if (xTaskCreatePinnedToCore(task, "wakeword", 6144, this, 3, &task_, core) == pdPASS) return true;
  run_ = false; task_ = nullptr; mic->end(); delete mic; mic_ = nullptr;
  return false;
}

void HeyJarvis_WakeWord::stopMic() {
  run_ = false;
  while (task_) vTaskDelay(1);
}

void HeyJarvis_WakeWord::task(void *self) { static_cast<HeyJarvis_WakeWord *>(self)->micLoop(); }

void HeyJarvis_WakeWord::micLoop() {
  while (run_) if (!listen()) vTaskDelay(1);
  static_cast<Mic *>(mic_)->end(); delete static_cast<Mic *>(mic_); mic_ = nullptr;
  task_ = nullptr;
  vTaskDelete(nullptr);
}
#elif defined(ARDUINO_ARCH_RP2040)
bool HeyJarvis_WakeWord::startMic(int bclk, int ws, int sd, int) {
  if (!ready_ || mic_) return ready_ && mic_;
  Mic *mic = new Mic();
  if (!mic->begin(bclk, ws, sd)) { delete mic; return false; }
  mic_ = mic;
  return true;
}

void HeyJarvis_WakeWord::stopMic() {
  if (mic_) { static_cast<Mic *>(mic_)->end(); delete static_cast<Mic *>(mic_); }
  mic_ = nullptr;
}
#endif

#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_RP2040)
bool HeyJarvis_WakeWord::listen() {
  int32_t raw[160]; int16_t pcm[160]; bool any = false;
  while (size_t n = static_cast<Mic *>(mic_)->read(raw, 160)) {
    any = true;
    for (size_t i = 0; i < n; i++) {           // remove the microphone's constant offset (kept in 1/16384), then the boost
      const int32_t x = raw[i] >> 8;
      offset_ += (int32_t)((((int64_t)x << 14) - offset_) >> 8);
      const int64_t y = ((int64_t)(x - (int32_t)(offset_ >> 14)) * gain_) >> 16;
      pcm[i] = (int16_t)(y > 32767 ? 32767 : y < -32767 ? -32767 : y);
    }
    feed(pcm, n);
#if defined(ESP_PLATFORM)
    break;
#endif
  }
  return any;
}
#endif
