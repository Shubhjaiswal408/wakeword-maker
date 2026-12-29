# HeyJarvis_WakeWord

Offline "hey jarvis" wake word. The same ZIP works in the Arduino IDE and in ESP-IDF.

| Board | Microphone in the library | Work for the chip, estimated* |
|---|---|---|
| ESP32-S3 | yes | low |
| ESP32, ESP32-S2, ESP32-P4 | yes | medium |
| ESP32-C3, C5, C6 | yes | high |
| RP2350 (Raspberry Pi Pico 2) | yes, with the arduino-pico core | high |
| STM32 F4, F7, H7 and other Cortex-M4/M7/M33 | no, give your own audio to `feed()` | medium to high |
| RP2040 (first Pico) | yes | probably too slow |

*Counted in an emulator. Only the ESP32-S3 has been run on a real board. `wake.stepMicros()` shows the real time on yours: it must stay below 80000.

## Arduino IDE

1. Tools > Board > Boards Manager, install **esp32 by Espressif**, version 3.0 or newer.
2. Sketch > Include Library > Add .ZIP Library, and choose this ZIP.
3. File > Examples > HeyJarvis_WakeWord > **Listen**. Choose your board (for example **ESP32S3 Dev Module**) and upload.
4. Open the Serial Monitor at 115200 baud and say "hey jarvis".

## ESP-IDF (5.1 or newer)

1. Unzip it into the `components` folder of your project, so that you have `components/HeyJarvis_WakeWord/CMakeLists.txt`.
2. Add `HeyJarvis_WakeWord` to `REQUIRES` in `main/CMakeLists.txt`, and rename `main.c` to `main.cpp` if you have one.
3. In `idf.py menuconfig` set the CPU frequency to the highest value.

Or start from the ready project: `cd extras/esp-idf-example`, then `idf.py set-target esp32s3` (or your chip) and `idf.py flash monitor`. The code is in `main/main.cpp`.

## Wiring

| INMP441 | ESP32-S2, S3, C3, C5, C6, P4, RP2350 | first ESP32 |
|---|---|---|
| VDD | 3V3 | 3V3 |
| GND, L/R | GND | GND |
| SCK | GPIO 4 | GPIO 26 |
| WS | GPIO 5 | GPIO 25 |
| SD | GPIO 6 | GPIO 33 |

**Nothing is heard:** watch "loudness". If it does not jump when you speak, check the wiring. If it jumps but the word is missed, use `wake.setSensitivity(HeyJarvis_WakeWord::SENSITIVE)` or `wake.setGain(16)`.

**Wrong triggers:** use `wake.setSensitivity(HeyJarvis_WakeWord::STRICT)`.

**"Microphone did not start"** in the Arduino IDE: set Tools > PSRAM to Disabled, the library does not need it.

If your sketch is too big, in the Arduino IDE choose Tools > Partition Scheme > Huge APP. The model takes about 290 KB.

## Test report

Heard, out of 112 recordings of computer-made voices that training never used. Real people and real rooms can score lower.

| | STRICT | NORMAL | SENSITIVE |
|---|---|---|---|
| quiet room | 85.7% | 93.8% | 94.6% |
| TV on | 61.6% | 80.4% | 84.8% |
| 3 m away | 84.8% | 94.6% | 96.4% |
| Wrong triggers in 22.7 hours of talking (the limits were set on it) | 0 | 0 | 0 |
| Woken up by 114 similar phrases | 2 | 2 | 4 |

The model is built from LiveKit WakeWord (Apache License 2.0), see LICENSE and NOTICE. Some training noise (ESC-50) is licensed for non-commercial use only.
