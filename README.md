# Wake word maker

Type a word, get an Arduino library that hears it offline on an ESP32-S3.

## Make one on the website

Open **https://shubhjaiswal408.github.io/wakeword-maker/**, type a word and send the request. You need a free GitHub account. The library is ready after about 15 minutes, and finished ones are in the `libraries` folder.

Without the website: open a new issue with the title `Wake word: hey nova`. The link appears in the issue.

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

## Credits and licences

- Base model: LiveKit WakeWord, Apache License 2.0.
- Voices: Piper voices (LibriTTS-R, VCTK, L2-ARCTIC). L2-ARCTIC is for non-commercial use only.
- Sounds in the `data` branch: FLEURS (CC BY 4.0), Multilingual Spoken Words Corpus (CC BY 4.0), ESC-50 (CC BY-NC 3.0). They were cut, mixed and turned into features.

ESC-50 and L2-ARCTIC are non-commercial, so replace them and train again before you sell anything made here.
