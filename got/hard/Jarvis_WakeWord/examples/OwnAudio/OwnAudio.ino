// Use this when your project already reads the microphone itself.
// Pass every block of 16 kHz, 16-bit, mono samples to feed(). It returns true when it hears "jarvis".

#include <Jarvis_WakeWord.h>
#include <ESP_I2S.h>

Jarvis_WakeWord wake;
I2SClass mic;

void setup() {
  Serial.begin(115200);
  wake.begin();
  mic.setPins(4, 5, -1, 6);  // SCK, WS, no output, SD
  mic.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
}

void loop() {
  int32_t raw[256];
  int16_t pcm[256];
  size_t n = mic.readBytes((char *)raw, sizeof(raw)) / 4;
  for (size_t i = 0; i < n; i++) pcm[i] = constrain(raw[i] >> 13, -32767, 32767);
  if (wake.feed(pcm, n)) Serial.println("Heard \"jarvis\"!");
}
