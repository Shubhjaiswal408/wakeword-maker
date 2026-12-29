// Use this when your project already reads the microphone itself, or on a board for which the library has no startMic().
// Pass every block of 16 kHz, 16-bit, mono samples to feed(). It returns true when it hears "hey jarvis".

#include <HeyJarvis_WakeWord.h>

HeyJarvis_WakeWord wake;

#if defined(ESP_PLATFORM)
#include <ESP_I2S.h>
I2SClass mic;
void startAudio() {
  mic.setPins(4, 5, -1, 6);  // SCK, WS, no output, SD
  mic.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
}
size_t readAudio(int16_t *pcm, size_t count) {
  int32_t raw[256];
  size_t n = mic.readBytes((char *)raw, (count < 256 ? count : 256) * 4) / 4;
  for (size_t i = 0; i < n; i++) pcm[i] = constrain(raw[i] >> 13, -32767, 32767);
  return n;
}
#else
void startAudio() {}                                         // start your microphone here
size_t readAudio(int16_t *pcm, size_t count) { return 0; }   // fill pcm with new samples and return how many
#endif

void setup() {
  Serial.begin(115200);
  if (!wake.begin()) Serial.println("Not enough memory");
  startAudio();
}

void loop() {
  int16_t pcm[256];
  size_t n = readAudio(pcm, 256);
  if (wake.feed(pcm, n)) Serial.println("Heard \"hey jarvis\"!");
}
