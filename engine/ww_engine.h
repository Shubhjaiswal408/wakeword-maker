// Streaming wake word engine: 16 kHz audio in, one score every 80 ms. No heap use after begin(), no other libraries.
#pragma once
#include <stdint.h>
#include <stddef.h>
#ifndef WW_NS
#define WW_NS wwengine
#endif
namespace WW_NS {

struct Layer { uint32_t w; uint32_t scale; uint16_t rows, cols; };  // offsets into the weight arrays

class Engine {
 public:
  static constexpr int kStep = 1280;       // samples per step (80 ms)
  bool begin();                            // allocates about 85 KB, returns false if there is no room
  void end();
  void reset();                            // forget everything heard so far
  float step(const int16_t *pcm);          // exactly kStep samples -> score (higher = more certain)
 private:
  struct State;
  State *s_ = nullptr;
  void melFrame(const int16_t *pcm, float *out);
  void stem(float *out);
  void block(int i, const float *in, float *out);
  void headStep(const float *in, float *emb);
  float classify(const float *emb);
};
}  // namespace
