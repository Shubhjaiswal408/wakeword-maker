// "hey jarvis" wake word. Works offline, in the Arduino IDE and in ESP-IDF. Made with Waketlist.
//
//   #include <HeyJarvis_WakeWord.h>
//   HeyJarvis_WakeWord wake;
//   setup():  wake.begin();  wake.startMic(BCLK, WS, SD);
//   loop():   if (wake.heard()) { ... }
#pragma once
#include <stddef.h>
#include <stdint.h>
#ifdef ARDUINO
#include <Arduino.h>
#elif defined(ESP_PLATFORM)
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#endif
#include "ww_engine.h"

class HeyJarvis_WakeWord {
 public:
  enum Sensitivity { STRICT, NORMAL, SENSITIVE };  // fewer wrong triggers ... hears more

  bool begin();                                    // call once in setup(); false = not enough memory
#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_RP2040)
  bool startMic(int bclk, int ws, int sd, int core = 0);  // I2S microphone such as INMP441; listens in the background (on RP2350 and RP2040: inside heard(), so call that often)
  void stopMic();
#endif
  bool feed(const int16_t *samples, size_t count);  // instead of startMic(): your own 16 kHz mono audio, any amount
  bool heard();                                     // true once after each time the word was heard

  void setSensitivity(Sensitivity s);
  void setGain(float g) { gain_ = (int32_t)(g * 256); }  // microphone boost for startMic(), default 8
  float score() const { return score_; }            // newest score; the word counts as heard above threshold()
  float threshold() const { return threshold_; }
  int level() const { return level_; }              // loudness of the last 80 ms, 0..32767, to check the wiring
  uint32_t stepMicros() const { return stepUs_; }   // calculation time for each 80 ms of audio
  static const char *phrase() { return "hey jarvis"; }

 private:
#if defined(ESP_PLATFORM)
  static void task(void *self);
  void micLoop();
  TaskHandle_t task_ = nullptr;
#endif
  bool listen();
  WW_NS::Engine engine_;
  int16_t buf_[WW_NS::Engine::kStep];
  size_t fill_ = 0;
  int hold_ = 0;
  int32_t gain_ = 8 * 256;
  int64_t offset_ = 0;
  volatile float score_ = -99, threshold_ = 0;
  volatile int level_ = 0;
  volatile uint32_t stepUs_ = 0;
  volatile bool heard_ = false, run_ = false;
  bool ready_ = false;
  void *mic_ = nullptr;
};
