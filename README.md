# Waketlist

Type a word, get a library that hears it offline on an ESP32-S3. It also compiles for the other ESP32 chips, Raspberry Pi Pico 2 and STM32 F4/H7, but has only been run on a real ESP32-S3 so far. The same ZIP works in the Arduino IDE and in ESP-IDF (5.1 or newer).

## Make one on the website

Open **https://shubhjaiswal408.github.io/wakeword-maker/**, type a word and wait. No account is needed. The library is ready after 25 to 35 minutes, and finished ones are in the `libraries` folder.

Without the website: open a new issue with the title `Wake word: hey nova`. The link appears in the issue.

The website can also run a finished word in the browser, through the visitor's microphone. `tools/web.py` compiles the library's own engine for that (`libraries/*.wasm`).

`helper/` is a small Cloudflare Worker (free plan). It lets visitors make a word without a GitHub account. Its address goes into `HELPER` in `docs/app.js`, and its GitHub token is stored only in Cloudflare.

## Make one on your own computer (Linux, Python 3.12, g++)

```
git clone --branch data --depth 1 <this repository> base
./setup.sh
gh release download sounds-1 -D base      # hours of real phone calls
python make.py "hey nova"
```

The library is then in `out/`. No graphics card is needed.

For Hindi (`hi`), Spanish (`es`), German (`de`) or French (`fr`):

```
git clone --branch lang-hi --depth 1 <this repository> lang && cp lang/*.npz lang/lang.json base/
./setup.sh hi
python make.py "नमस्ते रोबो" --lang hi
```

## Good words

Two words, such as "hey nova" or "hi jolly". Many single words, such as "robot", do not pass the test and get no download; "hey robot" did. Languages other than English are newer and less tested.

## How it works

1. `wwm/voices.py` speaks the word 1,800 times with about 800 computer voices, plus 900 sound-alikes such as "hey lava".
2. `wwm/train.py` mixes them with rooms, noise and other talkers, and trains only the last part of a free model made by LiveKit. It does this twice and keeps the best result, or the average of both. Then `wwm/look.py` trains a small second net on the mistakes of the first one.
3. `make.py` tests it with voices it never heard and with hours of normal talking, and picks the three limits.
4. `tools/` writes the model as C++ and packs it with the engine in `engine/`.

For other languages, `wwm/languages.py` picks the voices and the sound-alikes. `tools/language.py` prepares hours of real talking in that language (branches `lang-..`).

`vtest/` runs the finished library in the ESP32-S3 emulator.

## Compared with Espressif's WakeNet

`compare/` holds the test program and every result. The workflow "Compare with WakeNet" repeats the false trigger test on GitHub's computers. Waketlist is an independent project, not affiliated with Espressif. WakeNet, ESP32 and ESP-IDF are names of Espressif's products.

- WakeNet models and engine: [ESP-SR](https://github.com/espressif/esp-sr), Espressif MIT License. The programs in `compare/rig` contain its engine and may only be used with Espressif chips.
- Talking for the false trigger test: [Earnings-21](https://github.com/revdotcom/speech-datasets) by Rev ([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)). Recordings of real people saying the words: [Picovoice wake word benchmark](https://github.com/Picovoice/wake-word-benchmark). Neither is copied into this repository.

## Credits and licences

- Base model: [LiveKit WakeWord](https://github.com/livekit/livekit-wakeword), Apache License 2.0. Parts of its code are in `wwm/lkt`, changed for this project.
- Voices, through [Piper](https://github.com/rhasspy/piper): LibriTTS-R and VCTK (CC BY 4.0), L2-ARCTIC ([CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)).
- Voices for the exam only, never for training: [Kokoro v1.0](https://huggingface.co/hexgrad/Kokoro-82M) (Apache License 2.0). Noise for the exam: background sounds of [Speech Commands](https://arxiv.org/abs/1804.03209) by Google ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
- Voices for other languages: [Supertonic 3](https://github.com/supertone-inc/supertonic) by Supertone (code MIT, model OpenRAIL-M). Piper voices: Pratham and Priyamvada ([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)), Rohan (IndicTTS, IIT Madras), Sharvard (CC BY 3.0), Claude (Apache 2.0), Ald (Unlicense), Daniela (CC BY-SA 4.0), Thorsten (CC0), UPMC (CC BY-SA 4.0), SIWIS (CC BY 4.0).
- The `lang-..` branches hold features calculated from FLEURS by Google (CC BY 4.0).
- The `data` branch holds sounds and features cut, mixed or calculated from:
  - [Earnings-21](https://github.com/revdotcom/speech-datasets) by Rev ([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)): 14 calls, none of them used in the comparison.
  - [Earnings-22](https://github.com/revdotcom/speech-datasets) by Rev ([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)), in the release `sounds-1`: 95 calls. 30 other calls were kept for one final test and never used for training.
  - FLEURS by Google ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
  - [Multilingual Spoken Words Corpus](https://mlcommons.org/datasets/multilingual-spoken-words/) by MLCommons ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
  - [ESC-50](https://github.com/karolpiczak/ESC-50) by Karol J. Piczak ([CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/)). The author of every clip is listed in its [LICENSE file](https://github.com/karolpiczak/ESC-50/blob/master/LICENSE).
- Fonts on the website: Archivo and Red Hat Mono ([SIL Open Font License](https://openfontlicense.org/)).

**Non-commercial use only.** ESC-50, L2-ARCTIC and two Hindi voices do not allow commercial use, so do not sell the `data` branch or anything made here. To sell, replace them and train again.
