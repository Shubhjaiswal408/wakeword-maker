# Wake word maker

Type a word, get an Arduino library that hears it offline on an ESP32-S3.

## Make one on GitHub

1. Open **Actions > Make a wake word > Run workflow**.
2. Type the word, for example `hey nova`, and press **Run workflow**.
3. When it is done, open the run and download **arduino-library**. It holds the library ZIP and a test report.

## Make one on your own computer (Linux, Python 3.12, g++)

```
git clone --branch data --depth 1 <this repository> base
./setup.sh
python make.py "hey nova"
```

The library is then in `out/`. No graphics card is needed.

## Good words

Three or more syllables, such as "hey nova" or "jarvis one". Short words cause more mistakes. English pronunciation only for now.

## How it works

1. `wwm/voices.py` speaks the word 1,800 times with about 800 computer voices, plus 900 sound-alikes such as "hey lava".
2. `wwm/train.py` mixes them with rooms, noise and other talkers, and trains only the last part of a free model made by LiveKit.
3. `make.py` tests it with voices it never heard and with hours of normal talking, and picks the three limits.
4. `tools/` writes the model as C++ and packs it with the engine in `engine/`.

`vtest/` runs the finished library in the ESP32-S3 emulator.

The base model is LiveKit WakeWord (Apache License 2.0). The noise recordings (ESC-50) are for non-commercial use only, so replace them before selling anything made here.
