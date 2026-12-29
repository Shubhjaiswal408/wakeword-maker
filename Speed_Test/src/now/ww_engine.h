// Streaming wake word engine: 16 kHz audio in, one score every 80 ms. No heap use after begin(), no other libraries.
#pragma once
#include <stdint.h>
#include <stddef.h>
#undef WW_NS
#define WW_NS wnow
namespace WW_NS {
extern uint32_t P_[4][32]; extern const int8_t *w8_; extern const int16_t *w16_; extern const int32_t *w32_; extern const uint32_t kBytes[3];

struct Layer { uint32_t w, m; uint16_t rows, cols; };                 // 8-bit weights; per row: how to bring the sum to the next scale, and what to add
struct Sum { uint32_t w; uint8_t shift; };                            // 16-bit weights of a weighted sum, one channel at a time

class Engine {
 public:
  static constexpr int kStep = 1280;       // samples per step (80 ms)
  bool begin();                            // allocates about 60 KB, returns false if there is no room
  void end();
  void reset();                            // forget everything heard so far
  float step(const int16_t *pcm);          // exactly kStep samples -> score (higher = more certain)
 private:
  struct State;
  State *s_ = nullptr;
  void melFrame(const int16_t *pcm, int16_t *out);
  void stem(int16_t *out);
  void block(int i, const int16_t *in, int16_t *out);
  void headStep(const int16_t *in, int16_t *emb);
  float classify(const int16_t *emb);
  void follow(const int16_t *in);           // the second look, only in models that have one
  float judge(float first);
};
}  // namespace
