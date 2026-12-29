#pragma GCC optimize("O3")
#include "ww_engine.h"
#include "ww_model.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#if defined(ESP_PLATFORM)
#include "sdkconfig.h"
#include "esp_heap_caps.h"
#endif
#if defined(CONFIG_IDF_TARGET_ESP32S3)
extern "C" int dsps_dotprod_f32_aes3(const float *a, const float *b, float *out, int len);  // part of the ESP32 Arduino core
#endif

namespace WW_NS {
static inline float dot(const float *a, const float *b, int n) {  // a and b must be 16-byte aligned (3 times faster), n a multiple of 4
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  float r; dsps_dotprod_f32_aes3(a, b, &r, n); return r;
#else
  float s0 = 0, s1 = 0, s2 = 0, s3 = 0;
  for (int i = 0; i < n; i += 4) { s0 += a[i] * b[i]; s1 += a[i + 1] * b[i + 1]; s2 += a[i + 2] * b[i + 2]; s3 += a[i + 3] * b[i + 3]; }
  return s0 + s1 + s2 + s3;
#endif
}
static inline float relu(float v) { return v > 0 ? v : 0; }
static constexpr int kMel = 40, kStemCh = 80, kBlocks = 12, kEmb = 64, kHid = 32, kCtx = 16, kMaxCh = 100;
static constexpr int pad4(int n) { return (n + 3) & ~3; }

struct BlockCfg { uint8_t cin, cout, fin, fstride, tstride, dil; };
static const BlockCfg kCfg[kBlocks] = {{80, 40, 20, 1, 1, 1}, {40, 40, 20, 1, 1, 1}, {40, 60, 20, 2, 2, 1}, {60, 60, 10, 1, 1, 1},
  {60, 80, 10, 2, 2, 1}, {80, 80, 5, 1, 1, 2}, {80, 80, 5, 1, 1, 4}, {80, 80, 5, 1, 1, 8},
  {80, 100, 5, 1, 1, 1}, {100, 100, 5, 1, 1, 2}, {100, 100, 5, 1, 1, 4}, {100, 100, 5, 1, 1, 8}};

static constexpr int kHist[kBlocks] = {0, 120, 240, 420, 600, 840, 1240, 1960, 3320, 3620, 4120, 5020};  // sum of channels * (2 * dil + 1)

struct alignas(16) Engine::State {
  float audio[400];                         // last 25 ms
  float win[400], twr[256], twi[256];
  float mels[5][kMel]; int melPos;          // ring of the last 5 mel frames
  alignas(16) float stemW[kStemCh][28];                 // first layer, unpacked once
  alignas(16) float hist[6720]; uint8_t pos[kBlocks];     // what each block remembers, back to back
  alignas(16) float hd[5][5 * kMaxCh]; int hdPos;
  alignas(16) float emb[kCtx][kEmb]; int embPos;
  alignas(16) float c1[kCtx][kHid], c2[kCtx][kHid];
  alignas(16) float a[20 * kStemCh], b[20 * kStemCh], t[20 * kStemCh], row[4 * kMaxCh], re[512], im[512];
};

// out[k][r] = in[k] . W[r], for n inputs. The 16-bit weights are unpacked one row at a time into fast memory.
static void mul(const Layer &L, const float *in, int inStride, int n, float *out, int outStride, float *row) {
  const int16_t *w = ww_weights + L.w; const float *sc = ww_floats + L.scale; int c4 = pad4(L.cols);
  for (int i = L.cols; i < c4; i++) row[i] = 0;
  for (int r = 0; r < L.rows; r++, w += L.cols) {
    float s = sc[r];
    for (int i = 0; i < L.cols; i++) row[i] = w[i] * s;
    for (int k = 0; k < n; k++) out[k * outStride + r] = dot(in + k * inStride, row, c4);
  }
}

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
  for (int i = 0; i < 400; i++) S.win[i] = 0.5f - 0.5f * cosf(2 * (float)M_PI * (i + 1) / 401);
  for (int i = 0; i < 256; i++) { S.twr[i] = cosf(2 * (float)M_PI * i / 512); S.twi[i] = -sinf(2 * (float)M_PI * i / 512); }
  memset(S.stemW, 0, sizeof(S.stemW));
  for (int c = 0; c < kStemCh; c++) for (int i = 0; i < 25; i++) S.stemW[c][i] = ww_weights[ww_stem.w + c * 25 + i] * ww_floats[ww_stem.scale + c];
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
  static const int16_t quiet[kStep] = {0};
  for (int i = 0; i < 40; i++) step(quiet);  // settle on silence
}

void Engine::melFrame(const int16_t *pcm, float *out) {
  State &S = *s_;
  memmove(S.audio, S.audio + 160, 240 * sizeof(float));
  for (int i = 0; i < 160; i++) S.audio[240 + i] = pcm[i] * (1.0f / 32767);
  // 512-point real FFT as a 256-point complex one
  float *re = S.re, *im = S.im; const int N = 256;
  auto x = [&](int i) { return i < 112 ? 0.f : S.audio[i - 112] * S.win[i - 112]; };
  for (int i = 0, j = 0; i < N; i++) { re[j] = x(2 * i); im[j] = x(2 * i + 1); int m = N >> 1; while (m && (j & m)) { j ^= m; m >>= 1; } j |= m; }
  for (int len = 2; len <= N; len <<= 1) {
    int h = len / 2, st = 512 / len;
    for (int k = 0; k < h; k++) {
      float wr = S.twr[k * st], wi = S.twi[k * st];
      for (int i = k; i < N; i += len) {
        float tr = re[i + h] * wr - im[i + h] * wi, ti = re[i + h] * wi + im[i + h] * wr;
        re[i + h] = re[i] - tr; im[i + h] = im[i] - ti; re[i] += tr; im[i] += ti;
      }
    }
  }
  float *p = S.t;                           // power spectrum, 257 values
  p[0] = (re[0] + im[0]) * (re[0] + im[0]); p[256] = (re[0] - im[0]) * (re[0] - im[0]);
  for (int k = 1; k < 256; k++) {
    int m = N - k; float er = (re[k] + re[m]) * .5f, ei = (im[k] - im[m]) * .5f, qr = (im[k] + im[m]) * .5f, qi = (re[m] - re[k]) * .5f;
    float r = er + qr * S.twr[k] - qi * S.twi[k], i = ei + qr * S.twi[k] + qi * S.twr[k]; p[k] = r * r + i * i;
  }
  const float *f = ww_mel;
  for (int b = 0; b < kMel; b++) {
    float e = 0; for (int k = ww_mel_start[b], n = ww_mel_len[b]; n > 0; n--, k++) e += p[k] * *f++;
    out[b] = (logf(e + ww_mel_floor) + ww_mel_offset) * (1.0f / ww_mel_scale);
  }
}

void Engine::stem(float *out) {             // out[20][80]
  State &S = *s_; alignas(16) float patch[28] = {0}; const float *A = ww_floats + ww_stem_bn, *B = A + kStemCh;
  for (int f = 0; f < 20; f++) {
    for (int i = 0; i < 5; i++) { int q = 2 * f + i - 2; for (int j = 0; j < 5; j++) patch[i * 5 + j] = q < 0 || q >= kMel ? 0 : S.mels[(S.melPos + j) % 5][q]; }
    for (int c = 0; c < kStemCh; c++) out[f * kStemCh + c] = relu(dot(patch, S.stemW[c], 28) * A[c] + B[c]);
  }
}

// One time step of a block. For blocks that halve the rate, out is null on the skipped steps.
void Engine::block(int i, const float *in, float *out) {
  State &S = *s_; const BlockCfg &C = kCfg[i]; const ModelBlock &M = ww_blocks[i]; const int c = C.cout, F = C.fin, Fo = F / C.fstride, H = 2 * C.dil + 1;
  uint8_t &pos = S.pos[i]; float *hs = S.hist + kHist[i], *slot = hs + pos * c; pos = (pos + 1) % H;
  const float *x = in;
  if (C.cin != c) {
    mul(M.proj, in, C.cin, F, S.b, c, S.row); const float *A = ww_floats + M.projBn, *B = A + c;
    for (int f = 0; f < F; f++) for (int k = 0; k < c; k++) S.b[f * c + k] = relu(S.b[f * c + k] * A[k] + B[k]);
    x = S.b;
  }
  const float *w = ww_floats + M.fw; memset(slot, 0, c * sizeof(float)); float *y2 = S.t;
  for (int f = 0; f < Fo; f++) {
    int q = f * C.fstride, sub = f / (Fo / 5); const float *A = ww_floats + M.fBn + sub * c, *B = A + 5 * c, *x0 = q ? x + (q - 1) * c : nullptr, *x1 = x + q * c, *x2 = q + 1 < F ? x + (q + 1) * c : nullptr; float *o = y2 + f * c;
    for (int k = 0; k < c; k++) { float v = x1[k] * w[c + k]; if (x0) v += x0[k] * w[k]; if (x2) v += x2[k] * w[2 * c + k]; v = v * A[k] + B[k]; o[k] = v; slot[k] += v; }
  }
  for (int k = 0; k < c; k++) slot[k] *= 1.0f / Fo;
  if (!out) return;
  const float *h0 = hs + pos * c, *h1 = hs + (pos + C.dil) % H * c, *h2 = slot, *tw = ww_floats + M.tw, *A = ww_floats + M.tBn, *B = A + c;
  float *u = S.row + 2 * kMaxCh, *y = S.row + 3 * kMaxCh;
  for (int k = 0; k < c; k++) { float v = (h0[k] * tw[k] + h1[k] * tw[c + k] + h2[k] * tw[2 * c + k]) * A[k] + B[k]; u[k] = v / (1 + expf(-v)); }
  mul(M.tp, u, c, 1, y, c, S.row);
  bool skip = C.cin == c && C.fstride == 1 && C.tstride == 1;
  for (int f = 0; f < Fo; f++) for (int k = 0; k < c; k++) { int z = f * c + k; out[z] = relu(y2[z] + y[k] + (skip ? x[z] : 0)); }
}

void Engine::headStep(const float *in, float *emb) {
  State &S = *s_; const int c = kMaxCh; memcpy(S.hd[S.hdPos], in, 5 * c * sizeof(float)); S.hdPos = (S.hdPos + 1) % 5;
  const float *w = ww_floats + ww_head_dw; float *x = S.t; memset(x, 0, 5 * c * sizeof(float));
  for (int f = 0; f < 5; f++) for (int i = 0; i < 5; i++) {
    int q = f + i - 2; if (q < 0 || q > 4) continue;
    for (int j = 0; j < 5; j++) { const float *h = S.hd[(S.hdPos + j) % 5] + q * c, *g = w + (i * 5 + j) * c; float *o = x + f * c; for (int k = 0; k < c; k++) o[k] += h[k] * g[k]; }
  }
  mul(ww_head_pw, x, c, 5, S.b, 200, S.row); const float *A = ww_floats + ww_head_bn, *B = A + 200;
  float *m = S.t; for (int k = 0; k < 200; k++) { float v = 0; for (int f = 0; f < 5; f++) v += relu(S.b[f * 200 + k] * A[k] + B[k]); m[k] = v * 0.2f; }
  mul(ww_out, m, 200, 1, emb, kEmb, S.row); const float *bi = ww_floats + ww_out_bias; for (int k = 0; k < kEmb; k++) emb[k] += bi[k];
}

float Engine::classify(const float *emb) {  // two small convolutions over the last 16 steps, only what changed is recomputed
  State &S = *s_; int n = S.embPos; memcpy(S.emb[n], emb, sizeof(S.emb[0])); S.embPos = (n + 1) % kCtx;
  auto E = [&](int i) { return S.emb[(n + 1 + i) % kCtx]; };  // i = 0 oldest .. 15 newest
  auto C1 = [&](int i) { return S.c1[(n + 1 + i) % kCtx]; };
  auto C2 = [&](int i) { return S.c2[(n + 1 + i) % kCtx]; };
  float *g = S.t; const int W1 = 3 * kEmb, W2 = 3 * kHid;
  auto put = [](float *d, const float *v, int m) { if (v) memcpy(d, v, m * sizeof(float)); else memset(d, 0, m * sizeof(float)); };
  const float *in1[3][3] = {{E(13), E(14), E(15)}, {nullptr, E(0), E(1)}, {E(14), E(15), nullptr}};
  for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) put(g + i * W1 + j * kEmb, in1[i][j], kEmb);
  float *o = S.b; mul(ww_c1, g, W1, 3, o, kHid, S.row); const float *b1 = ww_floats + ww_c1_bias;
  for (int i = 0; i < 3; i++) for (int k = 0; k < kHid; k++) o[i * kHid + k] = relu(o[i * kHid + k] + b1[k]);
  memcpy(C1(14), o, sizeof(S.c1[0])); const float *first = o + kHid, *last = o + 2 * kHid;
  const float *in2[5][3] = {{C1(12), C1(13), C1(14)}, {nullptr, first, C1(1)}, {first, C1(1), C1(2)}, {C1(13), C1(14), last}, {C1(14), last, nullptr}};
  for (int i = 0; i < 5; i++) for (int j = 0; j < 3; j++) put(g + i * W2 + j * kHid, in2[i][j], kHid);
  float *q = S.a; mul(ww_c2, g, W2, 5, q, kHid, S.row); const float *b2 = ww_floats + ww_c2_bias, *lw = ww_floats + ww_lin; float r = 0;
  for (int i = 0; i < 5; i++) for (int k = 0; k < kHid; k++) q[i * kHid + k] = relu(q[i * kHid + k] + b2[k]);
  memcpy(C2(13), q, sizeof(S.c2[0]));
  for (int k = 0; k < kHid; k++) { float v = 0; for (int i = 1; i < 5; i++) v += q[i * kHid + k]; for (int i = 2; i < 14; i++) v += C2(i)[k]; r += v * lw[k]; }
  return r / kCtx + lw[kHid];
}

float Engine::step(const int16_t *pcm) {
  State &S = *s_; float *x = S.a; alignas(16) float emb[kEmb];
  for (int m = 0; m < 8; m++) {
    melFrame(pcm + m * 160, S.mels[S.melPos]); S.melPos = (S.melPos + 1) % 5;
    if (!(m & 1)) continue;
    stem(x); block(0, x, x); block(1, x, x);
    bool on2 = (m & 3) == 3; block(2, x, on2 ? x : nullptr); if (!on2) continue;
    block(3, x, x); block(4, x, m == 7 ? x : nullptr); if (m != 7) continue;
    for (int i = 5; i < kBlocks; i++) block(i, x, x);
    headStep(x, emb);
  }
  return classify(emb);
}
}  // namespace
