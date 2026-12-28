#!/bin/bash
# One time: Python packages and the three free voice packs (about 280 MB).
set -e; cd "$(dirname "$0")"
pip install -q torch --index-url https://download.pytorch.org/whl/cpu
pip install -q -r requirements.txt
mkdir -p voices
while read -r sum v; do
  [ -d voices/$v ] && continue
  curl -fsSL -o voices/v.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$v.tar.bz2
  echo "$sum  voices/v.tar.bz2" | sha256sum -c --quiet      # stop if the file is not the one we know
  tar xjf voices/v.tar.bz2 -C voices && rm voices/v.tar.bz2
done <<'LIST'
10dc268f3e371696d721486123e2705a9fc1faa113491979fde4d88dba1f1b1c vits-piper-en_US-libritts_r-medium
abafd35bdab0a72a3c6b947228ae3cccdf3624db83313c77d1abb5cbc75e1f64 vits-piper-en_GB-vctk-medium
d6cde876d7a04502c5f2cb7e2f7413c0040629bc0ba6a5c07b32f27c02c96ed0 vits-piper-en_US-l2arctic-medium
LIST
