# Jarvis_WakeWord

Offline "jarvis" wake word for ESP32-S3. The same ZIP works in the Arduino IDE and in ESP-IDF.

## Arduino IDE

1. Tools > Board > Boards Manager, install **esp32 by Espressif**, version 3.0 or newer.
2. Sketch > Include Library > Add .ZIP Library, and choose this ZIP.
3. File > Examples > Jarvis_WakeWord > **Listen**. Choose the board **ESP32S3 Dev Module** and upload.
4. Open the Serial Monitor at 115200 baud and say "jarvis".

## ESP-IDF (5.1 or newer)

1. Unzip it into the `components` folder of your project, so that you have `components/Jarvis_WakeWord/CMakeLists.txt`.
2. Add `Jarvis_WakeWord` to `REQUIRES` in `main/CMakeLists.txt`, and rename `main.c` to `main.cpp` if you have one.
3. In `idf.py menuconfig` set the CPU frequency to 240 MHz.

Or start from the ready project: `cd extras/esp-idf-example`, then `idf.py set-target esp32s3` and `idf.py flash monitor`. The code is in `main/main.cpp`.

## Wiring

| INMP441 | ESP32-S3 |
|---|---|
| VDD | 3V3 |
| GND, L/R | GND |
| SCK | GPIO 4 |
| WS | GPIO 5 |
| SD | GPIO 6 |

**Nothing is heard:** watch "loudness". If it does not jump when you speak, check the wiring. If it jumps but the word is missed, use `wake.setSensitivity(Jarvis_WakeWord::SENSITIVE)` or `wake.setGain(16)`.

**Wrong triggers:** use `wake.setSensitivity(Jarvis_WakeWord::STRICT)`.

**"Microphone did not start"** in the Arduino IDE: set Tools > PSRAM to Disabled, the library does not need it.

If your sketch is too big, in the Arduino IDE choose Tools > Partition Scheme > Huge APP. The model takes about 220 KB.

## Test report

experiment

The model is built from LiveKit WakeWord (Apache License 2.0), see LICENSE and NOTICE. Some training noise (ESC-50) is licensed for non-commercial use only.
