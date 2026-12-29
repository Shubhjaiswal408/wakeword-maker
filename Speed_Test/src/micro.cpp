// Small loops that show what single instructions and the flash memory cost on the ESP32-S3.
#include <Arduino.h>
#include "esp_heap_caps.h"
#include "esp32s3/rom/cache.h"
#include "micro.h"
#define N 512
#define LOOP(name, body)                                                                                     \
  static uint32_t IRAM_ATTR __attribute__((noinline)) name(const uint8_t *p, uint8_t *q) {                   \
    uint32_t t0, t1, n = N, a = 4, b = 5, c = 6; float f = 1.0f, g = 1.0001f, h = 0.5f;                       \
    asm volatile("movi %4, 0\nwsr.sar %4\nmovi %4, 4\nee.zero.qacc\nee.zero.accx\nee.zero.q q0\nee.zero.q q1\nee.zero.q q2\nee.zero.q q3\nee.zero.q q4\nee.zero.q q5\nee.zero.q q6\nee.zero.q q7\nmemw\nrsr.ccount %0\nloopgtz %7, 1f\n" body "1:\nrsr.ccount %1\n"       \
                 : "=&a"(t0), "=&a"(t1), "+a"(p), "+a"(q), "+a"(a), "+a"(b), "+a"(c), "+a"(n), "+f"(f), "+f"(g), "+f"(h) : : "memory"); \
    return t1 - t0;                                                                                          \
  }
// %2 = pointer to read, %3 = pointer to write, %4 %5 %6 = numbers, %8 %9 %10 = floats
LOOP(e_nop, "nop\n")
LOOP(e_vld, "ee.vld.128.ip q0, %2, 16\n")
LOOP(e_vst, "ee.vst.128.ip q0, %3, 16\n")
LOOP(e_vst0, "ee.vst.128.ip q0, %3, 0\nnop\nnop\n")
LOOP(e_copy, "ee.vld.128.ip q0, %2, 16\nee.vst.128.ip q0, %3, 16\n")
LOOP(e_copy2, "ee.vld.128.ip q0, %2, 16\nnop\nee.vst.128.ip q0, %3, 16\n")
LOOP(e_mac_now, "ee.vmulas.s16.accx.ld.ip q0, %2, 16, q0, q1\nee.vld.128.ip q1, %3, 16\n")
LOOP(e_mac_gap, "ee.vld.128.ip q1, %3, 16\nee.vmulas.s16.accx.ld.ip q0, %2, 16, q0, q3\nee.vld.128.ip q3, %3, 0\nee.vmulas.s16.accx.ld.ip q2, %2, -16, q2, q1\n")
LOOP(e_mac8, "ee.vmulas.s8.accx.ld.ip q0, %2, 16, q0, q1\n")
LOOP(e_acc, "ee.vmulas.s16.accx q0, q1\n")
LOOP(e_acc_ld, "ee.vld.128.ip q0, %2, 16\nee.vmulas.s16.accx q0, q1\n")
LOOP(e_qacc, "ee.vmulas.s16.qacc.ld.ip q0, %2, 16, q2, q1\n")
LOOP(e_qacc_dep, "ee.vmulas.s16.qacc.ld.ip q0, %2, 16, q0, q1\n")
LOOP(e_vsm, "ee.vsmulas.s16.qacc.ld.incp q0, %2, q2, q1, 0\n")
LOOP(e_vsm_dep, "ee.vsmulas.s16.qacc.ld.incp q0, %2, q0, q1, 0\n")
LOOP(e_vsm8, "ee.vsmulas.s8.qacc.ld.incp q0, %2, q2, q1, 0\n")
LOOP(e_src, "ee.srcmb.s16.qacc q3, %4, 0\n")
LOOP(e_src_st, "ee.srcmb.s16.qacc q3, %4, 0\nee.vst.128.ip q3, %3, 0\n")
LOOP(e_mac_src, "ee.vmulas.s16.qacc q0, q1\nee.srcmb.s16.qacc q3, %4, 0\n")
LOOP(e_src_mac, "ee.srcmb.s16.qacc q3, %4, 0\nee.vmulas.s16.qacc q0, q1\n")
LOOP(e_srs, "ee.vmulas.s16.accx q0, q1\nee.srs.accx %5, %4, 0\n")
LOOP(e_srs_use, "ee.srs.accx %5, %4, 0\nadd %6, %6, %5\n")
LOOP(e_vmul, "ee.vmul.s16 q3, q0, q1\n")
LOOP(e_vmul_use, "ee.vmul.s16 q3, q0, q1\nee.vadds.s16 q2, q2, q3\n")
LOOP(e_vadds, "ee.vadds.s16 q3, q0, q1\nee.vmax.s16 q2, q3, q1\n")
LOOP(e_unpack, "ee.vld.128.ip q0, %2, 16\nee.vcmp.lt.s8 q1, q0, q2\nee.vzip.8 q0, q1\nee.vst.128.ip q0, %3, 0\nee.vst.128.ip q1, %3, 0\n")
LOOP(e_unpack2, "ee.vld.128.ip q0, %2, 16\nnop\nee.vcmp.lt.s8 q1, q0, q2\nee.vzip.8 q0, q1\n")
LOOP(e_ldbc, "ee.vldbc.16.ip q0, %2, 2\n")
LOOP(e_l32, "l32i %4, %2, 0\nl32i %5, %2, 4\n")
LOOP(e_l32use, "l32i %4, %2, 0\nadd %5, %5, %4\n")
LOOP(e_s32, "s32i %4, %3, 0\n")
LOOP(e_mul, "mull %4, %5, %6\n")
LOOP(e_muluse, "mull %4, %5, %6\nadd %5, %4, %6\n")
LOOP(e_mulsh, "mulsh %4, %5, %6\n")
LOOP(e_mulshuse, "mulsh %4, %5, %6\nadd %5, %4, %6\n")
LOOP(e_minmax, "max %4, %5, %6\nmin %5, %4, %6\n")
LOOP(e_fmul, "mul.s %8, %9, %10\n")
LOOP(e_fmuluse, "mul.s %8, %9, %10\nadd.s %10, %8, %9\n")
LOOP(e_madd, "madd.s %8, %9, %10\n")
LOOP(e_lsi, "lsi %8, %2, 0\nlsi %9, %2, 4\n")
LOOP(e_lsiuse, "lsi %8, %2, 0\nmadd.s %10, %8, %9\n")
LOOP(e_ssi, "ssi %8, %3, 0\n")
LOOP(e_j, "j 2f\nnop\n2:\n")
LOOP(e_br, "bnez %4, 2f\nnop\n2:\n")
LOOP(e_brnot, "beqz %4, 2f\nnop\n2:\n")
LOOP(e_wsum, "l32i %4, %3, 0\nl32i %5, %3, 4\nee.vld.128.ip q0, %4, 0\nee.vld.128.ip q1, %5, 0\ns32i %4, %3, 8\nee.vmulas.s16.qacc q0, q1\ns32i %5, %3, 12\n")
LOOP(e_fft, "ee.fft.r2bf.s16 q0, q1, q2, q3, 0\n")
LOOP(e_cmul, "ee.fft.cmul.s16.ld.xp q0, %2, %6, q1, q2, q3, 0\n")
struct Test { const char *name; uint32_t (*run)(const uint8_t *, uint8_t *); };
#define T(x) {#x, x}
static const Test kTests[] = {T(e_nop), T(e_vld), T(e_vst), T(e_vst0), T(e_copy), T(e_copy2), T(e_mac_now), T(e_mac_gap), T(e_mac8), T(e_acc), T(e_acc_ld), T(e_qacc), T(e_qacc_dep), T(e_vsm), T(e_vsm_dep), T(e_vsm8), T(e_src), T(e_src_st), T(e_mac_src), T(e_src_mac), T(e_srs), T(e_srs_use), T(e_vmul), T(e_vmul_use), T(e_vadds), T(e_unpack), T(e_unpack2), T(e_ldbc), T(e_l32), T(e_l32use), T(e_s32), T(e_mul), T(e_muluse), T(e_mulsh), T(e_mulshuse), T(e_minmax), T(e_fmul), T(e_fmuluse), T(e_madd), T(e_lsi), T(e_lsiuse), T(e_ssi), T(e_j), T(e_br), T(e_brnot), T(e_fft)};

uint32_t IRAM_ATTR __attribute__((noinline)) readLines(const uint8_t *p, int lines) {
  uint32_t t0 = ESP.getCycleCount();
  asm volatile("loopgtz %1, 1f\nee.vld.128.ip q0, %0, 16\nee.vld.128.ip q1, %0, 16\n1:\n" : "+a"(p) : "a"(lines) : "memory");
  return ESP.getCycleCount() - t0;
}
static uint32_t IRAM_ATTR __attribute__((noinline)) hop(const uint8_t *p, int lines, int step) {   // one word from places that lie far apart
  uint32_t t0 = ESP.getCycleCount(), s = 0; for (int i = 0; i < lines; i++) s += *(const volatile uint32_t *)(p + (size_t)i * step);
  t0 = ESP.getCycleCount() - t0; return t0 + (s == 0x12345678);
}
static uint32_t IRAM_ATTR __attribute__((noinline)) spin(int n) { uint32_t t0 = ESP.getCycleCount(); asm volatile("loopgtz %0, 1f\nnop\nnop\nnop\nnop\n1:\n" : : "a"(n)); return ESP.getCycleCount() - t0; }

void microInstructions() {
  uint8_t *a = (uint8_t *)heap_caps_aligned_alloc(16, N * 16 + 64, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT), *b = (uint8_t *)heap_caps_aligned_alloc(16, N * 16 + 64, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  if (!a || !b) { Serial.println("no memory"); return; }
  memset(a, 1, N * 16 + 64); memset(b, 1, N * 16 + 64);
  for (const Test &t : kTests) { uint32_t best = ~0u; for (int i = 0; i < 5; i++) best = min(best, t.run(a, b)); Serial.printf("I %s %.2f\n", t.name, best / (float)N); }
  heap_caps_free(a); heap_caps_free(b);
}
void microFlash(const uint8_t *flash, const char *what) {
  const uint32_t A = ((uint32_t)flash + 63) & ~63u; const uint8_t *p = (const uint8_t *)A; const int L = 512;     // 16 KB
  uint32_t best = ~0u, far = ~0u, hit = ~0u;
  for (int i = 0; i < 4; i++) { readLines(p + 65536, 1024); readLines(p + 98304, 1024); best = min(best, readLines(p, L)); hit = min(hit, readLines(p, L)); }
  for (int i = 0; i < 4; i++) { readLines(p + 65536, 1024); readLines(p + 98304, 1024); far = min(far, hop(p, 64, 1056)); }
  Serial.printf("F %s: in a row %.1f clocks per 32 bytes, already in the cache %.1f, far apart %.1f\n", what, best / (float)L, hit / (float)L, far / 64.f);
}
void microPreload(const uint8_t *flash) {
  const uint32_t A = ((uint32_t)flash + 63) & ~63u; const uint8_t *p = (const uint8_t *)A; const int L = 512;
  for (int round = 0; round < 2; round++) {
    readLines(p + 65536, 1024); readLines(p + 98304, 1024);
    uint32_t t0 = ESP.getCycleCount(); uint32_t was = Cache_Start_DCache_Preload(A, L * 32, 0); uint32_t t1 = ESP.getCycleCount();
    uint32_t w = 0; while (!Cache_DCache_Preload_Done() && ESP.getCycleCount() - t0 < 2400000) w++;
    uint32_t t2 = ESP.getCycleCount(); Cache_End_DCache_Preload(was); uint32_t r = readLines(p, L);
    Serial.printf("L preload 16 KB: call %u, done after %u (%.1f per line), reading it then %.1f per line, polls %u\n", (unsigned)(t1 - t0), (unsigned)(t2 - t0), (t2 - t0) / (float)L, r / (float)L, (unsigned)w);
    readLines(p + 65536, 1024); readLines(p + 98304, 1024);
    uint32_t s0 = spin(20000); was = Cache_Start_DCache_Preload(A, L * 32, 0); uint32_t s1 = spin(20000); const bool done = Cache_DCache_Preload_Done(); while (!Cache_DCache_Preload_Done()) {} Cache_End_DCache_Preload(was);
    Serial.printf("L calculating %u alone, %u while loading, loaded by then: %d\n", (unsigned)s0, (unsigned)s1, done);
    readLines(p + 65536, 1024); readLines(p + 98304, 1024);
    was = Cache_Start_DCache_Preload(A, L * 32, 0); r = readLines(p, L); while (!Cache_DCache_Preload_Done()) {} Cache_End_DCache_Preload(was);
    Serial.printf("L reading right behind the preload %.1f per line\n", r / (float)L);
  }
}
void microAutoload(const uint8_t *flash) {
  const uint32_t A = ((uint32_t)flash + 63) & ~63u; const uint8_t *p = (const uint8_t *)A; const int L = 512;
  for (int trigger = 0; trigger < 3; trigger += 2) for (int size = 0; size < 4; size++) {
    struct autoload_config c = {}; c.ena = 3; c.order = 0; c.trigger = trigger; c.size = size;
    struct autoload_region_config r = {}; r.region = 0; r.ena = 1; r.addr = A; r.size = L * 32; Cache_Config_DCache_Region_Autoload(&r);
    readLines(p + 65536, 1024); readLines(p + 98304, 1024);
    Cache_Config_DCache_Autoload(&c); Cache_Enable_DCache_Autoload(); uint32_t t = readLines(p, L); Cache_Disable_DCache_Autoload();
    Serial.printf("A autoload trigger %d size %d: %.1f per line\n", trigger, size, t / (float)L);
  }
}
