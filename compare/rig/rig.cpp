// Wake word test rig: runs Espressif's WakeNet / MultiNet on audio read from an SD card image.
#include <Arduino.h>
#include "driver/sdmmc_host.h"
#include "sdmmc_cmd.h"
#include "esp_partition.h"
extern "C" {
#include "esp_wn_iface.h"
#include "esp_wn_models.h"
#include "esp_mn_iface.h"
#include "esp_mn_models.h"
#include "esp_mn_speech_commands.h"
#include "model_path.h"
}
#ifdef WN10ONLY
// Newest WakeNet library (esp-sr 3.0), only its WakeNet10 engine.
extern "C" const esp_wn_iface_t esp_sr_wakenet10_quantized;
extern "C" const esp_wn_iface_t *esp_wn_handle_from_name(const char *) { return &esp_sr_wakenet10_quantized; }
#endif
#ifdef SWAES
// The emulator's AES unit hangs when it writes to PSRAM through DMA. Decrypt block by block instead, same key and same result.
extern "C" int esp_aes_crypt_ecb(void *ctx, int mode, const unsigned char *in, unsigned char *out);
extern "C" int __wrap_esp_aes_crypt_ctr(void *ctx, size_t len, size_t *off, unsigned char *nc, unsigned char *sb, const unsigned char *in, unsigned char *out) {
  size_t n = *off;
  while (len--) {
    if (!n) { int r = esp_aes_crypt_ecb(ctx, 1, nc, sb); if (r) return r; for (int i = 15; i >= 0; i--) if (++nc[i]) break; }
    *out++ = *in++ ^ sb[n]; n = (n + 1) & 15;
  }
  *off = n; return 0;
}
#endif
#ifdef FPFIX
// The faster emulator lacks two float helper instructions (recip0.s, rsqrt0.s). Emulate them in software.
#include "freertos/xtensa_api.h"
#include "freertos/xtensa_context.h"
#include <math.h>
static uint32_t fs[16]; static volatile uint32_t nfix = 0;
#define SV(n) asm volatile("rfr %0, f" #n : "=r"(fs[n]));
#define LD(n) asm volatile("wfr f" #n ", %0" : : "r"(fs[n]));
static void __attribute__((noinline)) fpcalc(uint32_t ins) {
  int r = (ins >> 12) & 15, s = (ins >> 8) & 15; float x; memcpy(&x, &fs[s], 4);
  float y = ((ins & 0xFF) == 0x80) ? 1.0f / x : 1.0f / sqrtf(x); memcpy(&fs[r], &y, 4);
}
static void illegal(XtExcFrame *f) {
  SV(0) SV(1) SV(2) SV(3) SV(4) SV(5) SV(6) SV(7) SV(8) SV(9) SV(10) SV(11) SV(12) SV(13) SV(14) SV(15)
  uint32_t a = f->pc & ~3u; uint64_t w = ((uint64_t)((uint32_t *)a)[1] << 32) | ((uint32_t *)a)[0];
  uint32_t ins = (w >> ((f->pc & 3) * 8)) & 0xFFFFFF;
  if ((ins & 0xFF00FF) == 0xFA0080 || (ins & 0xFF00FF) == 0xFA00A0) { fpcalc(ins); nfix++; f->pc += 3; }
  else { ets_printf("ERR ill %06x at %08x\n", (unsigned)ins, (unsigned)f->pc); while (1) {} }
  LD(0) LD(1) LD(2) LD(3) LD(4) LD(5) LD(6) LD(7) LD(8) LD(9) LD(10) LD(11) LD(12) LD(13) LD(14) LD(15)
}
#endif
static sdmmc_card_t card;
static bool sdInit() {
  sdmmc_host_t host = SDMMC_HOST_DEFAULT();
  host.flags = SDMMC_HOST_FLAG_1BIT;
  host.max_freq_khz = SDMMC_FREQ_DEFAULT;
  sdmmc_slot_config_t slot = SDMMC_SLOT_CONFIG_DEFAULT();
  slot.width = 1; slot.clk = GPIO_NUM_39; slot.cmd = GPIO_NUM_38; slot.d0 = GPIO_NUM_40;
  slot.flags |= SDMMC_SLOT_FLAG_INTERNAL_PULLUP;
  esp_err_t e = host.init(); if (e) { Serial.printf("host.init %d\n", e); return false; }
  e = sdmmc_host_init_slot(host.slot, &slot); if (e) { Serial.printf("slot %d\n", e); return false; }
  e = sdmmc_card_init(&host, &card); if (e) { Serial.printf("card %d\n", e); return false; }
  return true;
}
#define NB 32                      // sectors per read (16 KB)
static uint8_t *dmabuf; static uint32_t bufStart = 0xffffffff;
static const esp_partition_t *ap = nullptr;   // audio in flash (other emulator) instead of SD
static void readAt(uint32_t sector, uint32_t byteoff, void *out, size_t n) {
  if (ap) { esp_partition_read(ap, (size_t)sector * 512 + byteoff, out, n); return; }
  uint8_t *o = (uint8_t *)out; uint64_t pos = (uint64_t)sector * 512 + byteoff;
  while (n) {
    uint32_t s = pos / 512; uint32_t blk = s - (s % NB);
    if (blk != bufStart) {
      esp_err_t e = sdmmc_read_sectors(&card, dmabuf, blk, NB);
      if (e) { Serial.printf("ERR read %u %d\n", (unsigned)blk, e); while (1) delay(1000); }
      bufStart = blk;
    }
    size_t off = pos - (uint64_t)blk * 512; size_t c = min(n, (size_t)(NB * 512 - off));
    memcpy(o, dmabuf + off, c); o += c; pos += c; n -= c;
  }
}
struct Seg { uint32_t sector, n; };
static char cfg[512];
static String val(const char *k) {
  String s(cfg); int i = s.indexOf(String(k) + "="); if (i < 0) return "";
  int j = s.indexOf('\n', i); return s.substring(i + strlen(k) + 1, j < 0 ? s.length() : j);
}
struct Eng { esp_wn_iface_t *w; model_iface_data_t *d; float th; };
void setup() {
  Serial.begin(115200);
#ifdef FPFIX
  xt_set_exception_handler(0, illegal);
#endif
  Serial.printf("BOOT psram=%u heap=%u\n", (unsigned)ESP.getFreePsram(), (unsigned)ESP.getFreeHeap());
  dmabuf = (uint8_t *)heap_caps_malloc(NB * 512, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
  ap = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, (esp_partition_subtype_t)0x40, "audio");
  if (!ap && !sdInit()) { Serial.println("ERR sd"); return; }
  readAt(0, 0, cfg, 511);
  String mode = val("MODE"); int nseg = val("NSEG").toInt();
  Serial.printf("CFG mode=%s nseg=%d\n", mode.c_str(), nseg);
  srmodel_list_t *models = esp_srmodel_init("model");
  if (!models) { Serial.println("ERR models"); return; }
  for (int i = 0; i < models->num; i++) Serial.printf("MODEL %s\n", models->model_name[i]);
  int16_t *pcm; uint32_t t0 = millis(); uint64_t total = 0, us = 0; uint32_t frames = 0; uint32_t sum = 0;
  if (mode == "wn") {
    String list = val("ENG"); Eng e[12]; int ne = 0;
    while (list.length() && ne < 12) {           // name:mode:threshold(0=default),...
      int c = list.indexOf(','); String it = c < 0 ? list : list.substring(0, c); list = c < 0 ? "" : list.substring(c + 1);
      int a = it.indexOf(':'), b = it.indexOf(':', a + 1);
      String nm = it.substring(0, a); int md = it.substring(a + 1, b).toInt(); float th = it.substring(b + 1).toFloat();
      char *full = esp_srmodel_filter(models, nm.c_str(), NULL);
      if (!full) { Serial.printf("ERR no model %s\n", nm.c_str()); return; }
      e[ne].w = (esp_wn_iface_t *)esp_wn_handle_from_name(full);
      e[ne].d = e[ne].w->create(full, (det_mode_t)md);
      if (!e[ne].d) { Serial.printf("ERR create %s\n", full); return; }
      if (th > 0) e[ne].w->set_det_threshold(e[ne].d, th, 1);
      e[ne].th = e[ne].w->get_det_threshold(e[ne].d, 1);
      Serial.printf("ENG %d %s mode=%d th=%.4f chunk=%d rate=%d\n", ne, full, md, e[ne].th,
                    e[ne].w->get_samp_chunksize(e[ne].d), e[ne].w->get_samp_rate(e[ne].d));
      ne++;
    }
    int ck = e[0].w->get_samp_chunksize(e[0].d);
    pcm = (int16_t *)heap_caps_aligned_alloc(16, ck * 2, MALLOC_CAP_INTERNAL);
    for (int s = 0; s < nseg; s++) {
      Seg g; readAt(1, s * 8, &g, 8);
      for (uint32_t p = 0; p + ck <= g.n; p += ck) {
        readAt(g.sector, p * 2, pcm, ck * 2); total += ck; frames++; for (int q = 0; q < ck; q++) sum = sum * 31 + (uint16_t)pcm[q];
        for (int k = 0; k < ne; k++)
          if (e[k].w->detect(e[k].d, pcm) == WAKENET_DETECTED) Serial.printf("D %d %d %u\n", k, s, (unsigned)(p + ck));
      }
      if (s % 50 == 49) Serial.printf("P %d %u %u\n", s + 1, (unsigned)(total / 16000), (unsigned)(millis() - t0));
    }
  } else {
    char *full = esp_srmodel_filter(models, val("ENG").c_str(), NULL);
    esp_mn_iface_t *m = esp_mn_handle_from_name(full);
    model_iface_data_t *d = m->create(full, val("DUR").toInt());
    esp_mn_commands_alloc(m, d); esp_mn_commands_clear();
    String ph = val("PHRASES"); int id = 1;                 // text or text/phonemes, comma separated
    while (ph.length()) {
      int c = ph.indexOf(','); String it = c < 0 ? ph : ph.substring(0, c); ph = c < 0 ? "" : ph.substring(c + 1);
      int sl = it.indexOf('/'); esp_err_t r;
      if (sl > 0) r = esp_mn_commands_phoneme_add(id, it.substring(0, sl).c_str(), it.substring(sl + 1).c_str());
      else r = esp_mn_commands_add(id, it.c_str());
      Serial.printf("PHRASE %d '%s' %d\n", id, it.c_str(), r); id++;
    }
    esp_mn_error_t *er = esp_mn_commands_update(); if (er) Serial.printf("PHRASE_ERR %d\n", er->num);
    esp_mn_commands_print();
    float th = val("TH").toFloat(); if (th > 0) m->set_det_threshold(d, th);
    int ck = m->get_samp_chunksize(d); Serial.printf("MN %s chunk=%d num=%d psram=%u heap=%u\n", full, ck, m->get_samp_chunknum(d), (unsigned)ESP.getFreePsram(), (unsigned)ESP.getFreeHeap());
    pcm = (int16_t *)heap_caps_aligned_alloc(16, ck * 2, MALLOC_CAP_INTERNAL);
    int CL = val("CL").toInt(), VB = val("VB").toInt(), LM = val("LM").toInt();
    if (LM) m->switch_loader_mode(d, (esp_mn_loader_mode_t)LM);
    for (int s = 0; s < nseg; s++) {
      Seg g; readAt(1, s * 8, &g, 8); if (s) m->clean(d);
      for (uint32_t p = 0; p + ck <= g.n; p += ck) {
        readAt(g.sector, p * 2, pcm, ck * 2); total += ck; frames++; for (int q = 0; q < ck; q++) sum = sum * 31 + (uint16_t)pcm[q];
        esp_mn_state_t st = m->detect(d, pcm);
        if (st == ESP_MN_STATE_DETECTED) {
          esp_mn_results_t *r = m->get_results(d);
          Serial.printf("M %d %u", s, (unsigned)(p + ck));
          for (int i = 0; i < r->num; i++) Serial.printf(" %d:%.4f", r->command_id[i], r->prob[i]);
          Serial.printf(" |%s|%s\n", r->string, r->raw_string); if (CL) m->clean(d);
        } else if (st == ESP_MN_STATE_TIMEOUT) {
          if (VB) { esp_mn_results_t *r = m->get_results(d); Serial.printf("T %d %u |%s|%s\n", s, (unsigned)(p + ck), r->string, r->raw_string); }
          m->clean(d);
        }
      }
      if (s % 50 == 49) Serial.printf("P %d %u %u\n", s + 1, (unsigned)(total / 16000), (unsigned)(millis() - t0));
    }
  }
#ifdef FPFIX
  Serial.printf("NFIX %u\n", (unsigned)nfix);
#endif
  Serial.printf("SUM %08x\n", (unsigned)sum); Serial.printf("DONE audio_s=%u ms=%u frames=%u\n", (unsigned)(total / 16000), (unsigned)(millis() - t0), (unsigned)frames);
}
void loop() { delay(1000); }
