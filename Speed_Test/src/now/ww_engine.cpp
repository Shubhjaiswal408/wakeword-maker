#pragma GCC optimize("O3")
#include "ww_engine.h"
#include "ww_model.h"
#include "esp_cpu.h"
namespace WW_NS { const int8_t *w8_ = ww_w8_; const int16_t *w16_ = ww_i16_; const int32_t *w32_ = ww_i32_; const uint32_t kBytes[3] = {sizeof(ww_w8_), sizeof(ww_i16_), sizeof(ww_i32_)};
#define ww_w8 w8_
#define ww_i16 w16_
#define ww_i32 w32_
uint32_t P_[4][32]; static int cur_;
struct T_ { uint32_t *p, t; T_(int a, int b) : p(&P_[a][b]), t(esp_cpu_get_cycle_count()) {} ~T_() { *p += esp_cpu_get_cycle_count() - t; } }; }
#include <math.h>
#include <stdlib.h>
#include <string.h>
#if defined(ESP_PLATFORM)
#include "sdkconfig.h"
#include "esp_heap_caps.h"
#endif
#if defined(CONFIG_IDF_TARGET_ESP32S3)
#define WW_SIMD 1
#elif defined(__XTENSA__)
#include <xtensa/config/core-isa.h>
#if XCHAL_HAVE_MAC16
#define WW_MAC16 1                          // ESP32 and ESP32-S2: one multiply and add per clock
#endif
#elif defined(__ARM_FEATURE_DSP)
#define WW_ARMDSP 1                         // Cortex-M4, M7, M33: two at once
#endif

// Chips without a floating-point unit (ESP32-S2, C3, C5, C6, RP2040) also get the sound spectrum in whole numbers.
#if !defined(WW_FIXED)
#if defined(__XTENSA__)
#include <xtensa/config/core-isa.h>
#define WW_FIXED !XCHAL_HAVE_FP
#elif (defined(__riscv) && !defined(__riscv_flen)) || (defined(__arm__) && !defined(__ARM_FP))
#define WW_FIXED 1
#else
#define WW_FIXED 0
#endif
#endif

// All the arithmetic between the sound spectrum and the score uses whole numbers, 8 at a time on the ESP32-S3.
// Other processors use the plain versions of the small functions below; the scores differ by less than 0.01.
namespace WW_NS {
static constexpr int kMel = 40, kStemCh = 80, kBlocks = 12, kEmb = 64, kHid = 32, kCtx = 16, kMaxCh = 112;
static constexpr int pad16(int n) { return (n + 15) & ~15; }
static inline int16_t sat(int32_t v) { return v > 32767 ? 32767 : v < -32768 ? -32768 : v; }

struct BlockCfg { uint8_t cin, cout, fin, fstride, tstride, dil; };
static const BlockCfg kCfg[kBlocks] = {{80, 40, 20, 1, 1, 1}, {40, 40, 20, 1, 1, 1}, {40, 60, 20, 2, 2, 1}, {60, 60, 10, 1, 1, 1},
  {60, 80, 10, 2, 2, 1}, {80, 80, 5, 1, 1, 2}, {80, 80, 5, 1, 1, 4}, {80, 80, 5, 1, 1, 8},
  {80, 100, 5, 1, 1, 1}, {100, 100, 5, 1, 1, 2}, {100, 100, 5, 1, 1, 4}, {100, 100, 5, 1, 1, 8}};
static constexpr int kHist[kBlocks] = {0, 144, 288, 480, 672, 912, 1312, 2032, 3392, 3728, 4288, 5296};  // sum of padded channels * (2 * dil + 1)

struct alignas(16) Engine::State {
#if WW_FIXED
  int16_t audio[400];                       // last 25 ms
  int32_t win[400], twr[256], twi[256];     // 2^31 = 1
  uint16_t mel[sizeof(ww_mel) / sizeof(ww_mel[0])]; int32_t log2[65], logUp, logAdd; uint64_t floor;
#else
  float audio[400];                         // last 25 ms
  float win[400], twr[256], twi[256];
#endif
  int16_t mels[5][kMel]; int melPos;        // ring of the last 5 mel frames
  int16_t silu[2][1026];                    // x * sigmoid(x) as a table, for -16..16 and for -128..128
  uint8_t pos[kBlocks]; int hdPos, embPos;
#if WW_SECOND                               // the second look, a small net that follows the sound all the time; its answer is only used when the first score is high
  alignas(16) int16_t s1[3][160], s2[5][64], s3[5][64], s4[14][32];
  int sPos, wait, since; float peak, bonus; // steps until the answer counts, steps since the first score was last high
#endif
  alignas(16) int16_t hist[7200];           // what each block remembers, back to back
  alignas(16) int16_t hd[5][5 * kMaxCh];
  alignas(16) int16_t emb[kCtx][kEmb], c1[kCtx][kHid], c2[kCtx][kHid];
  alignas(16) int16_t a[20 * kStemCh], b[20 * kStemCh], t[20 * kStemCh], u[kMaxCh], y[208], w16[480 + 8];
#if WW_FIXED
  int32_t re[256], im[256]; uint64_t pw[260];
#else
  alignas(16) float re[256], im[256], pw[260];
#endif
};

// One row of weights against n inputs: out[k * step] = limit((sum of x[k * c + i] * w[i]) * scale / 2^32 + plus). c is a multiple of 16.
// Inputs and weights are 16-byte aligned; one more block of 16 bytes may be read, not used.
#if WW_SIMD || WW_MAC16
#define WW_ROWS 1
static inline void row(const int16_t *x, const int16_t *w, int c, int n, int32_t scale, int32_t plus, int32_t low, int16_t *out, int step) {
#if WW_SIMD
  const int16_t *p; int32_t v, zero = 0; const int32_t top = 32767, bytes = step * 2, blocks = c / 8;
  asm volatile(
      "2:\n"
      "mov %3, %5\n"
      "ee.zero.accx\n"
      "ee.vld.128.ip q0, %0, 16\n"
      "ee.vld.128.ip q1, %3, 16\n"
      "loopgtz %6, 1f\n"
      "ee.vmulas.s16.accx.ld.ip q0, %0, 16, q0, q1\n"
      "ee.vld.128.ip q1, %3, 16\n"
      "1:\n"
      "ee.srs.accx %4, %7, 0\n"
      "addi %0, %0, -16\n"
      "mulsh %4, %4, %8\n"
      "addi %2, %2, -1\n"
      "add %4, %4, %9\n"
      "max %4, %4, %10\n"
      "min %4, %4, %11\n"
      "s16i %4, %1, 0\n"
      "add %1, %1, %12\n"
      "bnez %2, 2b\n"
      : "+a"(x), "+a"(out), "+a"(n), "=&a"(p), "=&a"(v) : "a"(w), "a"(blocks), "a"(zero), "a"(scale), "a"(plus), "a"(low), "a"(top), "a"(bytes) : "memory");
#elif WW_MAC16
  const int32_t blocks = c / 4, zero = 0;
  for (int k = 0; k < n; k++, x += c, out += step) {
    const int16_t *p = x - 2, *q = w - 2; int32_t r;
    asm volatile(
        "wsr.acclo %4\n"
        "wsr.acchi %4\n"
        "ldinc m0, %1\n"
        "ldinc m2, %2\n"
        "loopnez %3, 1f\n"
        "mula.dd.ll.ldinc m1, %1, m0, m2\n"
        "mula.dd.hh.ldinc m3, %2, m0, m2\n"
        "mula.dd.ll.ldinc m0, %1, m1, m3\n"
        "mula.dd.hh.ldinc m2, %2, m1, m3\n"
        "1:\n"
        "rsr.acclo %0\n"
        : "=a"(r), "+a"(p), "+a"(q) : "a"(blocks), "a"(zero) : "memory");
    r = (int32_t)(((int64_t)r * scale) >> 32) + plus; *out = r < low ? low : r > 32767 ? 32767 : r;
  }
#endif
}
// 8-bit weights from flash -> 16 bit in fast memory, n * 16 numbers
static inline void unpack(const int8_t *w, int16_t *o, int n) {
#if WW_SIMD
  asm volatile(
      "ee.zero.q q2\n"
      "loopgtz %2, 1f\n"
      "ee.vld.128.ip q0, %0, 16\n"
      "ee.vcmp.lt.s8 q1, q0, q2\n"
      "ee.vzip.8 q0, q1\n"
      "ee.vst.128.ip q0, %1, 16\n"
      "ee.vst.128.ip q1, %1, 16\n"
      "1:\n"
      : "+a"(w), "+a"(o) : "a"(n) : "memory");
#else
  for (int i = 0; i < n * 4; i++, w += 4, o += 4) { o[0] = w[0]; o[1] = w[1]; o[2] = w[2]; o[3] = w[3]; }
#endif
}
#endif
// out[i] = ((sum over the terms of x[i] * w[i]) >> shift) + add[i], limited to 16 bits, n * 8 numbers. A term with step 0 uses the same 8 numbers again and again.
struct Term { const int16_t *x, *w; int32_t dx, dw; };
alignas(16) static const int16_t kZero[8] = {0};
static void wsum(const Term *t, int terms, int shift, int16_t *out, int n, const int16_t *add = nullptr) { T_ z_(2, cur_);
  const int step = add ? 8 : 0; if (!add) add = kZero;
#if WW_SIMD
  Term k[25];
  for (int j = 0; j < terms; j++) k[j] = {t[j].x, t[j].w, t[j].dx * 2, t[j].dw * 2};
  while (n--) {
    Term *p = k; const int16_t *x, *w; int32_t dx, dw; const int addBytes = step * 2;
    asm volatile(
        "ee.zero.qacc\n"
        "loopgtz %9, 1f\n"
        "l32i %4, %0, 0\n"
        "l32i %5, %0, 4\n"
        "l32i %6, %0, 8\n"
        "l32i %7, %0, 12\n"
        "ee.vld.128.xp q0, %4, %6\n"
        "ee.vld.128.xp q1, %5, %7\n"
        "s32i %4, %0, 0\n"
        "ee.vmulas.s16.qacc q0, q1\n"
        "s32i %5, %0, 4\n"
        "addi %0, %0, 16\n"
        "1:\n"
        "ee.srcmb.s16.qacc q2, %8, 0\n"
        "ee.vld.128.xp q3, %2, %10\n"
        "ee.vadds.s16 q2, q2, q3\n"
        "ee.vst.128.ip q2, %1, 16\n"
        : "+a"(p), "+a"(out), "+a"(add), "=m"(k), "=&a"(x), "=&a"(w), "=&a"(dx), "=&a"(dw) : "a"(shift), "a"(terms), "a"(addBytes) : "memory");
  }
#else
  int32_t v[26 * 8]; n *= 8;
  if (!t[0].dw) {                           // a plain mean
    for (int i = 0; i < n; i++) v[i] = t[0].x[i] + t[1].x[i];
    for (int j = 2; j < terms; j++) { const int16_t *x = t[j].x; for (int i = 0; i < n; i++) v[i] += x[i]; }
    const int32_t w = t[0].w[0]; for (int i = 0; i < n; i++) v[i] = v[i] * w >> 4;
  } else {
    int j = terms % 3; const int16_t *x = t[0].x, *w = t[0].w, *y = t[1].x, *u = t[1].w;
    if (j == 1) for (int i = 0; i < n; i++) v[i] = (x[i] * w[i]) >> 4;
    else if (j == 2) for (int i = 0; i < n; i++) v[i] = ((x[i] * w[i]) >> 4) + ((y[i] * u[i]) >> 4);
    else memset(v, 0, n * sizeof(int32_t));
    for (; j < terms; j += 3) {
      const int16_t *x = t[j].x, *w = t[j].w, *y = t[j + 1].x, *u = t[j + 1].w, *z = t[j + 2].x, *q = t[j + 2].w;
      for (int i = 0; i < n; i++) v[i] += ((x[i] * w[i]) >> 4) + ((y[i] * u[i]) >> 4) + ((z[i] * q[i]) >> 4);
    }
  }
  shift -= 4; const int one = step / 8;
  for (int i = 0; i < n; i++, add += one) { const int32_t r = (v[i] >> shift) + *add; out[i] = r > 32767 ? 32767 : r < -32768 ? -32768 : r; }
#endif
}
static inline void relu(int16_t *x, int n) {      // n * 8 numbers
#if WW_SIMD
  asm volatile("ee.zero.q q1\nee.vld.128.ip q0, %0, 0\nloopgtz %1, 1f\nee.vmax.s16 q0, q0, q1\nee.vst.128.ip q0, %0, 16\nee.vld.128.ip q0, %0, 0\n1:\n" : "+a"(x) : "a"(n) : "memory");
#else
  for (int i = 0; i < n * 8; i++) if (x[i] < 0) x[i] = 0;
#endif
}

#if !WW_ROWS
// the sums of x[i] * w[i] for four rows of 8-bit weights that lie c apart
#if WW_ARMDSP
static inline void sums(const int16_t *x, const int8_t *w, int c, int len, int32_t *v) {
  for (int r = 0; r < 4; r += 2, w += 2 * c) {
    const int16_t *p = x; const int8_t *a = w, *b = w + c, *end = a + len; int32_t s = 0, t = 0, x0, x1, u, y, z;
    asm volatile(                           // 4 inputs and 2 x 4 weights a turn
        "1:\n"
        "ldr %[x0], [%[p]], #4\n"
        "ldr %[u], [%[a]], #4\n"
        "ldr %[x1], [%[p]], #4\n"
        "sxtb16 %[y], %[u]\n"
        "sxtb16 %[u], %[u], ror #8\n"
        "pkhbt %[z], %[y], %[u], lsl #16\n"
        "pkhtb %[y], %[u], %[y], asr #16\n"
        "ldr %[u], [%[b]], #4\n"
        "smlad %[s], %[x0], %[z], %[s]\n"
        "smlad %[s], %[x1], %[y], %[s]\n"
        "sxtb16 %[y], %[u]\n"
        "sxtb16 %[u], %[u], ror #8\n"
        "pkhbt %[z], %[y], %[u], lsl #16\n"
        "pkhtb %[y], %[u], %[y], asr #16\n"
        "smlad %[t], %[x0], %[z], %[t]\n"
        "smlad %[t], %[x1], %[y], %[t]\n"
        "cmp %[a], %[end]\n"
        "bne 1b\n"
        : [p] "+r"(p), [a] "+r"(a), [b] "+r"(b), [s] "+r"(s), [t] "+r"(t), [x0] "=&r"(x0), [x1] "=&r"(x1), [u] "=&r"(u), [y] "=&r"(y), [z] "=&r"(z), [end] "+r"(end)
        : : "cc", "memory");
    v[r] = s; v[r + 1] = t;
  }
}
#else
static inline void sums(const int16_t *x, const int8_t *w, int c, int len, int32_t *v) {
  const int8_t *a = w, *b = w + c, *d = b + c, *e = d + c; int32_t s = 0, t = 0, u = 0, y = 0;
  for (const int16_t *end = x + len; x < end; x += 4, a += 4, b += 4, d += 4, e += 4) {
    int32_t g = x[0]; s += g * a[0]; t += g * b[0]; u += g * d[0]; y += g * e[0];
    g = x[1]; s += g * a[1]; t += g * b[1]; u += g * d[1]; y += g * e[1];
    g = x[2]; s += g * a[2]; t += g * b[2]; u += g * d[2]; y += g * e[2];
    g = x[3]; s += g * a[3]; t += g * b[3]; u += g * d[3]; y += g * e[3];
  }
  v[0] = s; v[1] = t; v[2] = u; v[3] = y;
}
#endif
#endif
// out[k][r] = in[k] . W[r] on the next scale, for n inputs
static void mul(const Layer &L, const int16_t *in, int n, int16_t *out, int outStride, int16_t *w16, bool positive) { T_ z_(1, cur_);
  const int c = pad16(L.cols), low = positive ? 0 : -32768; const int8_t *w = ww_w8 + L.w; const int32_t *m = ww_i32 + L.m;
#if WW_ROWS
  for (int r = 0; r < L.rows; r++, w += c, m += 2) { unpack(w, w16, c / 16); row(in, w16, c, n, m[0], m[1], low, out + r, outStride); }
#else
  const int len = (L.cols + 3) & ~3; (void)w16;   // every row count is a multiple of 4: four rows share the reading of the inputs
  for (int r = 0; r < L.rows; r += 4, w += 4 * c, m += 8) {
    const int16_t *x = in; int16_t *o = out + r;
    for (int k = 0; k < n; k++, x += c, o += outStride) {
      int32_t v[4]; sums(x, w, c, len, v);
      for (int q = 0; q < 4; q++) { const int32_t u = (int32_t)(((int64_t)v[q] * m[2 * q]) >> 32) + m[2 * q + 1]; o[q] = u < low ? low : u > 32767 ? 32767 : u; }
    }
  }
#endif
}

#if WW_FIXED
static constexpr int kUp = 22, kDrop = 20;  // the loudest sample is brought to 2^21..2^22; low bits of the 64-bit powers that are dropped
#endif

#if WW_SECOND
static constexpr int kGap = 12, kAfter = 2;  // steps: a longer pause starts a new moment; the second look also hears this much after the word
#endif

bool Engine::begin() {
  if (s_) return true;
#if defined(ESP_PLATFORM)
  s_ = (State *)heap_caps_aligned_alloc(16, sizeof(State), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  if (!s_) s_ = (State *)heap_caps_aligned_alloc(16, sizeof(State), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
#else
  s_ = (State *)aligned_alloc(16, sizeof(State));
#endif
  if (!s_) return false;
  State &S = *s_;
#if WW_FIXED
  auto one = [](double v) { return (int32_t)lrint(v * 2147483647.0); };
  for (int i = 0; i < 400; i++) S.win[i] = one(0.5 - 0.5 * cos(2 * M_PI * (i + 1) / 401));
  for (int i = 0; i < 256; i++) { S.twr[i] = one(cos(2 * M_PI * i / 512)); S.twi[i] = one(-sin(2 * M_PI * i / 512)); }
  const int n = sizeof(ww_mel) / sizeof(ww_mel[0]); float top = 0; for (int i = 0; i < n; i++) top = fmaxf(top, ww_mel[i]);
  for (int i = 0; i < n; i++) S.mel[i] = (uint16_t)lrintf(ww_mel[i] / top * 65535);
  for (int i = 0; i < 65; i++) S.log2[i] = lrint(log2(1 + i / 64.0) * 65536);
  const double unit = ldexp(top / 65535.0 / 32767 / 32767, 2 + kDrop);      // what 1 in the sums of melFrame is worth, before the scaling of the sound
  S.floor = (uint64_t)ldexp(ww_mel_floor / unit, 2 * kUp);
  S.logUp = lrint(ww_mel_up * M_LN2 * 65536); S.logAdd = lrint((ww_mel_offset + log(unit)) * ww_mel_up);
#else
  for (int i = 0; i < 400; i++) S.win[i] = 0.5f - 0.5f * cosf(2 * (float)M_PI * (i + 1) / 401);
  for (int i = 0; i < 256; i++) { S.twr[i] = cosf(2 * (float)M_PI * i / 512); S.twi[i] = -sinf(2 * (float)M_PI * i / 512); }
#endif
  for (int t = 0; t < 2; t++) for (int i = 0; i < 1026; i++) { float up = t ? 256 : 2048, v = (i - 512) * 64 / up; S.silu[t][i] = (int16_t)lrintf(fminf(v / (1 + expf(-v)) * up, 32767)); }
  reset();
  return true;
}
void Engine::end() {
#if defined(ESP_PLATFORM)
  heap_caps_free(s_);
#else
  free(s_);
#endif
  s_ = nullptr;
}
void Engine::reset() {
  State &S = *s_;
  memset(S.audio, 0, sizeof(S.audio)); memset(S.mels, 0, sizeof(S.mels)); memset(S.hist, 0, sizeof(S.hist)); memset(S.pos, 0, sizeof(S.pos));
  memset(S.hd, 0, sizeof(S.hd)); memset(S.emb, 0, sizeof(S.emb)); memset(S.c1, 0, sizeof(S.c1)); memset(S.c2, 0, sizeof(S.c2));
  S.melPos = S.hdPos = S.embPos = 0;
#if WW_SECOND
  memset(S.s1, 0, sizeof(S.s1)); memset(S.s2, 0, sizeof(S.s2)); memset(S.s3, 0, sizeof(S.s3)); memset(S.s4, 0, sizeof(S.s4));
  S.sPos = S.wait = 0; S.since = kGap + 1; S.peak = S.bonus = 0;
#endif
  static const int16_t quiet[kStep] = {0};
  for (int i = 0; i < 40; i++) step(quiet);  // settle on silence
}

#if WW_FIXED
static inline int32_t mulh(int32_t a, int32_t b) { return (int32_t)(((int64_t)a * b) >> 32); }
void Engine::melFrame(const int16_t *pcm, int16_t *out) {  // the same steps as below in whole numbers, each frame scaled to its loudest sample
  State &S = *s_;
  memmove(S.audio, S.audio + 160, 240 * sizeof(S.audio[0])); memcpy(S.audio + 240, pcm, 160 * sizeof(S.audio[0]));
  int32_t top = 1; for (int i = 0; i < 400; i++) { const int32_t v = S.audio[i]; top |= v < 0 ? -v : v; }
  const int up = kUp - (32 - __builtin_clz(top));
  int32_t *re = S.re, *im = S.im; const int N = 256;
  for (int i = 0; i < N; i++) {
    const int j = ((i & 3) << 6 | (i & 12) << 2 | (i >> 2 & 12) | i >> 6), q = 2 * j - 112;
    re[i] = q < 0 ? 0 : mulh(S.audio[q] * (1 << up), S.win[q]) * 2; im[i] = q + 1 < 0 ? 0 : mulh(S.audio[q + 1] * (1 << up), S.win[q + 1]) * 2;
  }
  for (int h = 1, st = 128; h < N; h *= 4, st /= 4) for (int k = 0; k < h; k++) {
    const int t1 = k * st, t2 = 2 * t1, t3 = 3 * t1;
    const int32_t w1r = S.twr[t1], w1i = S.twi[t1], w2r = S.twr[t2], w2i = S.twi[t2], w3r = t3 < 256 ? S.twr[t3] : -S.twr[t3 - 256], w3i = t3 < 256 ? S.twi[t3] : -S.twi[t3 - 256];
    for (int32_t *r = re + k, *m = im + k, *end = re + N; r < end; r += 4 * h, m += 4 * h) {
      int32_t br = r[h], bi = m[h], cr = r[2 * h], ci = m[2 * h], dr = r[3 * h], di = m[3 * h];
      if (k) {
        int32_t v = (mulh(br, w1r) - mulh(bi, w1i)) * 2; bi = (mulh(br, w1i) + mulh(bi, w1r)) * 2; br = v;
        v = (mulh(cr, w2r) - mulh(ci, w2i)) * 2; ci = (mulh(cr, w2i) + mulh(ci, w2r)) * 2; cr = v;
        v = (mulh(dr, w3r) - mulh(di, w3i)) * 2; di = (mulh(dr, w3i) + mulh(di, w3r)) * 2; dr = v;
      }
      const int32_t s0r = r[0] + cr, s0i = m[0] + ci, s1r = r[0] - cr, s1i = m[0] - ci, s2r = br + dr, s2i = bi + di, s3r = br - dr, s3i = bi - di;
      r[0] = s0r + s2r; m[0] = s0i + s2i; r[2 * h] = s0r - s2r; m[2 * h] = s0i - s2i;
      r[h] = s1r + s3i; m[h] = s1i - s3r; r[3 * h] = s1r - s3i; m[3 * h] = s1i + s3r;
    }
  }
  auto power = [](int32_t r, int32_t i) { return (uint64_t)((int64_t)r * r + (int64_t)i * i) >> kDrop; };  // the values here are half of the real ones
  uint64_t *p = S.pw;
  p[0] = power((re[0] + im[0]) >> 1, 0); p[256] = power((re[0] - im[0]) >> 1, 0);
  for (int k = 1; k < 256; k++) {
    const int m = N - k; const int32_t er = (re[k] + re[m]) >> 2, ei = (im[k] - im[m]) >> 2, qr = (im[k] + im[m]) >> 1, qi = (re[m] - re[k]) >> 1;
    p[k] = power(er + mulh(qr, S.twr[k]) - mulh(qi, S.twi[k]), ei + mulh(qr, S.twi[k]) + mulh(qi, S.twr[k]));
  }
  const uint16_t *f = S.mel; const uint64_t floor = (S.floor >> (2 * (kUp - up))) + 1;
  for (int b = 0; b < kMel; b++) {
    uint64_t e = floor; for (int k = ww_mel_start[b], n = ww_mel_len[b]; n > 0; n--, k++) e += p[k] * *f++;
    const int lead = __builtin_clzll(e); const uint32_t v = (uint32_t)((e << lead) >> 32), i = v >> 25 & 63, part = v >> 9 & 65535;   // v = 1.xxx * 2^31
    const int32_t log = ((63 - lead - 2 * up) * 65536) + S.log2[i] + (int32_t)(((S.log2[i + 1] - S.log2[i]) * part) >> 16);
    out[b] = sat((int32_t)(((int64_t)log * S.logUp) >> 32) + S.logAdd);
  }
}
#else
void Engine::melFrame(const int16_t *pcm, int16_t *out) { T_ z_(0, 20);
  State &S = *s_;
  memmove(S.audio, S.audio + 160, 240 * sizeof(float));
  for (int i = 0; i < 160; i++) S.audio[240 + i] = pcm[i] * (1.0f / 32767);
  // 512-point real FFT as a 256-point complex one, four steps of radix 4
  float *re = S.re, *im = S.im; const int N = 256;
  for (int i = 0; i < N; i++) {
    const int j = ((i & 3) << 6 | (i & 12) << 2 | (i >> 2 & 12) | i >> 6), q = 2 * j - 112;
    re[i] = q < 0 ? 0.f : S.audio[q] * S.win[q]; im[i] = q + 1 < 0 ? 0.f : S.audio[q + 1] * S.win[q + 1];
  }
  for (int h = 1, st = 128; h < N; h *= 4, st /= 4) for (int k = 0; k < h; k++) {
    const int t1 = k * st, t2 = 2 * t1, t3 = 3 * t1;      // the table holds half a turn; the third factor may need the other half
    const float w1r = S.twr[t1], w1i = S.twi[t1], w2r = S.twr[t2], w2i = S.twi[t2], w3r = t3 < 256 ? S.twr[t3] : -S.twr[t3 - 256], w3i = t3 < 256 ? S.twi[t3] : -S.twi[t3 - 256];
    for (float *r = re + k, *m = im + k, *end = re + N; r < end; r += 4 * h, m += 4 * h) {
      const float br = r[h] * w1r - m[h] * w1i, bi = r[h] * w1i + m[h] * w1r, cr = r[2 * h] * w2r - m[2 * h] * w2i, ci = r[2 * h] * w2i + m[2 * h] * w2r, dr = r[3 * h] * w3r - m[3 * h] * w3i, di = r[3 * h] * w3i + m[3 * h] * w3r;
      const float s0r = r[0] + cr, s0i = m[0] + ci, s1r = r[0] - cr, s1i = m[0] - ci, s2r = br + dr, s2i = bi + di, s3r = br - dr, s3i = bi - di;
      r[0] = s0r + s2r; m[0] = s0i + s2i; r[2 * h] = s0r - s2r; m[2 * h] = s0i - s2i;
      r[h] = s1r + s3i; m[h] = s1i - s3r; r[3 * h] = s1r - s3i; m[3 * h] = s1i + s3r;
    }
  }
  T_ z2_(0, 21); float *p = S.pw;                          // power spectrum, 257 values
  p[0] = (re[0] + im[0]) * (re[0] + im[0]); p[256] = (re[0] - im[0]) * (re[0] - im[0]);
  for (int k = 1; k < 256; k++) {
    int m = N - k; float er = (re[k] + re[m]) * .5f, ei = (im[k] - im[m]) * .5f, qr = (im[k] + im[m]) * .5f, qi = (re[m] - re[k]) * .5f;
    float r = er + qr * S.twr[k] - qi * S.twi[k], i = ei + qr * S.twi[k] + qi * S.twr[k]; p[k] = r * r + i * i;
  }
  T_ z3_(0, 22); const float *f = ww_mel;
  for (int b = 0; b < kMel; b++) {
    float e = 0; for (int k = ww_mel_start[b], n = ww_mel_len[b]; n > 0; n--, k++) e += p[k] * *f++;
    out[b] = sat((int32_t)((logf(e + ww_mel_floor) + ww_mel_offset) * ww_mel_up));
  }
}
#endif

void Engine::stem(int16_t *out) { cur_ = 12; T_ z_(0, 12);            // out[20][80]
  State &S = *s_; int16_t *p = S.b;         // 20 patches of 5 x 5, 32 places each
  const int16_t *m[5]; for (int j = 0; j < 5; j++) m[j] = S.mels[(S.melPos + j) % 5];
  for (int f = 0; f < 20; f++, p += 32) {
    int16_t *d = p;
    for (int i = 0, q = 2 * f - 2; i < 5; i++, q++, d += 5) {
      if (q < 0 || q >= kMel) d[0] = d[1] = d[2] = d[3] = d[4] = 0;
      else { d[0] = m[0][q]; d[1] = m[1][q]; d[2] = m[2][q]; d[3] = m[3][q]; d[4] = m[4][q]; }
    }
    memset(d, 0, 7 * sizeof(int16_t));
  }
  mul(ww_stem, S.b, 20, out, kStemCh, S.w16, true);
}

// One time step of a block. For blocks that halve the rate, out is null on the skipped steps.
void Engine::block(int i, const int16_t *in, int16_t *out) { cur_ = i; T_ z_(0, i); 
  State &S = *s_; const BlockCfg &C = kCfg[i]; const ModelBlock &M = ww_blocks[i]; const int c = pad16(C.cout), g = (C.cout + 7) / 8, F = C.fin, Fo = F / C.fstride, H = 2 * C.dil + 1;
  uint8_t &pos = S.pos[i]; int16_t *hs = S.hist + kHist[i], *slot = hs + pos * c; pos = (pos + 1) % H;
  const int16_t *x = in;
  if (C.cin != C.cout) { mul(M.proj, in, F, S.b, c, S.w16, true); x = S.b; }
  int16_t *y2 = S.t; Term t[20];
  for (int f = 0; f < Fo; f++) {            // neighbours in frequency
    const int q = f * C.fstride; const int16_t *w = ww_i16 + M.f.w + f / (Fo / 5) * 4 * c; int n = 0;
    t[n++] = {x + q * c, w + 2 * c, 8, 8};
    if (q) t[n++] = {x + (q - 1) * c, w + c, 8, 8};
    if (q + 1 < F) t[n++] = {x + (q + 1) * c, w + 3 * c, 8, 8};
    wsum(t, n, M.f.shift, y2 + f * c, g, w);
  }
  alignas(16) int16_t mean[8]; for (int k = 0; k < 8; k++) mean[k] = 32768 / Fo;
  for (int f = 0; f < Fo; f++) t[f] = {y2 + f * c, mean, 8, 0};
  wsum(t, Fo, 15, slot, g);
  if (!out) return;
  const int16_t *w = ww_i16 + M.t.w; int16_t *u = S.u, *y = S.y;   // neighbours in time
  t[0] = {hs + pos * c, w + c, 8, 8}; t[1] = {hs + (pos + C.dil) % H * c, w + 2 * c, 8, 8}; t[2] = {slot, w + 3 * c, 8, 8};
  wsum(t, 3, M.t.shift, u, g, w); const int16_t *table = S.silu[M.wide];
  for (int k = 0; k < C.cout; k++) { int v = u[k] + 32768, j = v >> 6, r = v & 63; const int16_t *s = table + j; u[k] = s[0] + (((s[1] - s[0]) * r) >> 6); }
  mul(M.tp, u, 1, y, c, S.w16, false);
  w = ww_i16 + M.k.w;
  const int n = C.cin == C.cout && C.fstride == 1 && C.tstride == 1 ? 3 : 2;
  for (int f = 0; f < Fo; f++) {
    t[0] = {y2 + f * c, w, 8, 8}; t[1] = {y, w + c, 8, 8}; t[2] = {x + f * c, w + 2 * c, 8, 8};
    wsum(t, n, M.k.shift, out + f * c, g);
  }
  for (int f = 0; f < Fo; f++) relu(out + f * c, g);
}

void Engine::headStep(const int16_t *in, int16_t *emb) { cur_ = 13; T_ z_(0, 13); 
  State &S = *s_; const int c = kMaxCh; memcpy(S.hd[S.hdPos], in, 5 * c * sizeof(int16_t)); S.hdPos = (S.hdPos + 1) % 5;
  const int16_t *w = ww_i16 + ww_head_dw.w; Term t[25];
  for (int f = 0; f < 5; f++) {
    int n = 0;
    for (int i = 0; i < 5; i++) { int q = f + i - 2; if (q >= 0 && q < 5) for (int j = 0; j < 5; j++) t[n++] = {S.hd[(S.hdPos + j) % 5] + q * c, w + (i * 5 + j) * c, 8, 8}; }
    wsum(t, n, ww_head_dw.shift, S.t + f * c, 13);
  }
  mul(ww_head_pw, S.t, 5, S.b, 208, S.w16, true);
  alignas(16) int16_t mean[8]; for (int k = 0; k < 8; k++) mean[k] = 32768 / 5;
  for (int f = 0; f < 5; f++) t[f] = {S.b + f * 208, mean, 8, 0};
  wsum(t, 5, 15, S.y, 25);
  mul(ww_out, S.y, 1, emb, kEmb, S.w16, false);
}

float Engine::classify(const int16_t *emb) { cur_ = 14; T_ z_(0, 14);   // two small convolutions over the last 16 steps, only what changed is recomputed
  State &S = *s_; int n = S.embPos; memcpy(S.emb[n], emb, sizeof(S.emb[0])); S.embPos = (n + 1) % kCtx;
  auto E = [&](int i) { return S.emb[(n + 1 + i) % kCtx]; };  // i = 0 oldest .. 15 newest
  auto C1 = [&](int i) { return S.c1[(n + 1 + i) % kCtx]; };
  auto C2 = [&](int i) { return S.c2[(n + 1 + i) % kCtx]; };
  int16_t *g = S.t; const int W1 = 3 * kEmb, W2 = 3 * kHid;
  auto put = [](int16_t *d, const int16_t *v, int m) { if (v) memcpy(d, v, m * sizeof(int16_t)); else memset(d, 0, m * sizeof(int16_t)); };
  const int16_t *in1[3][3] = {{E(13), E(14), E(15)}, {nullptr, E(0), E(1)}, {E(14), E(15), nullptr}};
  for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) put(g + i * W1 + j * kEmb, in1[i][j], kEmb);
  int16_t *o = S.b; mul(ww_c1, g, 3, o, kHid, S.w16, true);
  memcpy(C1(14), o, sizeof(S.c1[0])); const int16_t *first = o + kHid, *last = o + 2 * kHid;
  const int16_t *in2[5][3] = {{C1(12), C1(13), C1(14)}, {nullptr, first, C1(1)}, {first, C1(1), C1(2)}, {C1(13), C1(14), last}, {C1(14), last, nullptr}};
  for (int i = 0; i < 5; i++) for (int j = 0; j < 3; j++) put(g + i * W2 + j * kHid, in2[i][j], kHid);
  int16_t *q = S.a; mul(ww_c2, g, 5, q, kHid, S.w16, true);
  memcpy(C2(13), q, sizeof(S.c2[0])); float r = 0;
  for (int k = 0; k < kHid; k++) { int32_t v = 0; for (int i = 1; i < 5; i++) v += q[i * kHid + k]; for (int i = 2; i < 14; i++) v += C2(i)[k]; r += v * ww_lin[k]; }
  return r / kCtx + ww_lin[kHid];
}

#if WW_SECOND
void Engine::follow(const int16_t *in) { cur_ = 15; T_ z_(0, 15);      // one step of the small net: four layers over the last 24 steps, only the newest place of each is calculated
  State &S = *s_; const int n = S.sPos; S.sPos = n == 209 ? 0 : n + 1;             // 210 = 3 * 5 * 14
  int16_t *g = S.b;
  for (int f = 0; f < 5; f++) mul(ww_look[f], in + f * 80, 1, S.s1[n % 3] + f * 32, 32, S.w16, true);
  for (int i = 0; i < 3; i++) memcpy(g + i * 160, S.s1[(n + 1 + i) % 3], sizeof(S.s1[0]));
  mul(ww_look[5], g, 1, S.s2[n % 5], 64, S.w16, true);
  for (int i = 0; i < 3; i++) memcpy(g + i * 64, S.s2[(n + 1 + 2 * i) % 5], sizeof(S.s2[0]));
  mul(ww_look[6], g, 1, S.s3[n % 5], 64, S.w16, true);
  for (int i = 0; i < 3; i++) memcpy(g + i * 64, S.s3[(n + 1 + 2 * i) % 5], sizeof(S.s3[0]));
  mul(ww_look[7], g, 1, S.s4[n % 14], 32, S.w16, true);
}

float Engine::judge(float first) {           // the first score, corrected by the second look once that has heard the end of the word
  State &S = *s_;
  if (first >= ww_look_from) {
    if (S.since > kGap) { S.wait = kAfter + 1; S.peak = first; }
    S.since = 0;
  } else if (S.since <= kGap) S.since++;
  if (S.since > kGap) return first;
  if (S.wait) {
    if (first > S.peak) S.peak = first;
    if (--S.wait) return ww_look_from;
    float v = ww_look_lin[14 * 32]; const float *w = ww_look_lin;
    for (int i = 0; i < 14; i++) { const int16_t *x = S.s4[(S.sPos + i) % 14]; for (int k = 0; k < 32; k++) v += x[k] * *w++; }
    S.bonus = ww_look_weight * (v > 15 ? 15 : v < -15 ? -15 : v);
    first = S.peak;
  }
  return first + S.bonus;
}
#endif

float Engine::step(const int16_t *pcm) {
  State &S = *s_; int16_t *x = S.a; alignas(16) int16_t emb[kEmb];
  for (int m = 0; m < 8; m++) {
    melFrame(pcm + m * 160, S.mels[S.melPos]); S.melPos = (S.melPos + 1) % 5;
    if (!(m & 1)) continue;
    stem(x); block(0, x, x); block(1, x, x);
    bool on2 = (m & 3) == 3; block(2, x, on2 ? x : nullptr); if (!on2) continue;
    block(3, x, x); block(4, x, m == 7 ? x : nullptr); if (m != 7) continue;
    for (int i = 5; i < 8; i++) block(i, x, x);
#if WW_SECOND
    follow(x);
#endif
    for (int i = 8; i < kBlocks; i++) block(i, x, x);
    headStep(x, emb);
  }
#if WW_SECOND
  return judge(classify(emb));
#else
  return classify(emb);
#endif
}
}  // namespace
