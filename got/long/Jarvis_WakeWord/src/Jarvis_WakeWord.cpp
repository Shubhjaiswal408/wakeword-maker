#include "Jarvis_WakeWord.h"
#include "ww_limits.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "esp_timer.h"

// The microphone, once for the Arduino IDE and once for ESP-IDF. Both read 32-bit samples, 16 kHz, left channel.
#ifdef ARDUINO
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
#else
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
#endif

bool Jarvis_WakeWord::begin() {
  if (!ready_) { setSensitivity(NORMAL); ready_ = engine_.begin(); }
  return ready_;
}

void Jarvis_WakeWord::setSensitivity(Sensitivity s) { threshold_ = ww_limits[s]; }

bool Jarvis_WakeWord::heard() {
  if (!heard_) return false;
  heard_ = false;
  return true;
}

bool Jarvis_WakeWord::feed(const int16_t *samples, size_t count) {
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
    int64_t t = esp_timer_get_time();
    score_ = engine_.step(buf_);
    stepUs_ = (uint32_t)(esp_timer_get_time() - t);
    if (hold_) hold_ = hold_ - 1;
    else if (score_ >= threshold_) { hit = true; heard_ = true; hold_ = 25; }  // wait 2 seconds before the next one
  }
  return hit;
}

bool Jarvis_WakeWord::startMic(int bclk, int ws, int sd, int core) {
  if (!ready_ || task_) return ready_ && task_;
  Mic *mic = new Mic();
  if (!mic->begin(bclk, ws, sd)) { delete mic; return false; }
  mic_ = mic; run_ = true;
  if (xTaskCreatePinnedToCore(task, "wakeword", 6144, this, 3, &task_, core) == pdPASS) return true;
  run_ = false; task_ = nullptr; mic->end(); delete mic; mic_ = nullptr;
  return false;
}

void Jarvis_WakeWord::stopMic() {
  run_ = false;
  while (task_) vTaskDelay(1);
}

void Jarvis_WakeWord::task(void *self) { static_cast<Jarvis_WakeWord *>(self)->micLoop(); }

void Jarvis_WakeWord::micLoop() {
  Mic *mic = static_cast<Mic *>(mic_);
  int32_t raw[160]; int16_t pcm[160];
  while (run_) {
    size_t n = mic->read(raw, 160);
    if (!n) { vTaskDelay(1); continue; }
    for (size_t i = 0; i < n; i++) {
      float x = raw[i] * (1.0f / 65536), y = x - dcIn_ + 0.995f * dcOut_;  // remove the microphone's constant offset
      dcIn_ = x; dcOut_ = y;
      pcm[i] = (int16_t)fminf(fmaxf(y * gain_, -32767.0f), 32767.0f);
    }
    feed(pcm, n);
  }
  mic->end(); delete mic; mic_ = nullptr;
  task_ = nullptr;
  vTaskDelete(nullptr);
}
