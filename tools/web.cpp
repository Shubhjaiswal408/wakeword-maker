// The same engine for a web page: lets people try a word with the computer's microphone.
#include "ww_engine.h"
#include "ww_limits.h"
static WW_NS::Engine e;
static int16_t pcm[WW_NS::Engine::kStep];
extern "C" {
__attribute__((export_name("start"))) int start() { return e.begin(); }
__attribute__((export_name("pcm"))) int16_t *buffer() { return pcm; }
__attribute__((export_name("step"))) float step() { return e.step(pcm); }
__attribute__((export_name("limit"))) float limit(int i) { return ww_limits[i]; }  // strict, normal, sensitive
}
