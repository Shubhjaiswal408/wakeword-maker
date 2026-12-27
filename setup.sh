#!/bin/bash
# One time: Python packages and the three free voice packs (about 280 MB).
set -e; cd "$(dirname "$0")"
pip install -q torch --index-url https://download.pytorch.org/whl/cpu
pip install -q -r requirements.txt
mkdir -p voices
for v in vits-piper-en_US-libritts_r-medium vits-piper-en_GB-vctk-medium vits-piper-en_US-l2arctic-medium; do
  [ -d voices/$v ] || curl -fsSL https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$v.tar.bz2 | tar xj -C voices
done
