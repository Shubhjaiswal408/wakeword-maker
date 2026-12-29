#!/bin/bash
# One time: Python packages and the free voice packs (about 700 MB).   ./setup.sh hi   adds the voices for Hindi.
set -e; cd "$(dirname "$0")"
pip install -q torch --index-url https://download.pytorch.org/whl/cpu
pip install -q -r requirements.txt
mkdir -p voices
while read -r sum lang v; do
  [ "$lang" = all ] || { [ "$lang" = other ] && [ -n "$1" ] && [ "$1" != en ]; } || [ "$lang" = "$1" ] || continue
  [ -d voices/$v ] && continue
  curl -fsSL -o voices/v.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$v.tar.bz2
  echo "$sum  voices/v.tar.bz2" | sha256sum -c --quiet      # stop if the file is not the one we know
  tar xjf voices/v.tar.bz2 -C voices && rm voices/v.tar.bz2
done <<'LIST'
10dc268f3e371696d721486123e2705a9fc1faa113491979fde4d88dba1f1b1c all vits-piper-en_US-libritts_r-medium
abafd35bdab0a72a3c6b947228ae3cccdf3624db83313c77d1abb5cbc75e1f64 all vits-piper-en_GB-vctk-medium
d6cde876d7a04502c5f2cb7e2f7413c0040629bc0ba6a5c07b32f27c02c96ed0 all vits-piper-en_US-l2arctic-medium
caf83305b2fecc84491e9581f31ef2c81d4e1dacb8b76a4e481ad3fb6d4bf25c all vits-piper-en_US-arctic-medium
15b6e7a545d899167a688a054b95730ec8cdfd35d27d00bab1dc5234c4a451a0 all vits-piper-en_GB-aru-medium
986f8279096a8feeba7debbb229c9d878cb52caed46ad53279b2a0557bf121d7 all kokoro-int8-multi-lang-v1_0
2084d321e1d2752f2b64ed3012ba27751df01a80da46f52920098cdcb7e35648 hi vits-piper-hi_IN-pratham-medium
399d91cc97eb288725633261f26b715f9a971e3bf7ec4fa1d7910cd0080d37eb hi vits-piper-hi_IN-priyamvada-medium
f0bb7781724951e9c90c49f68abfe821cffcbc198a9ae0031366d045a6ad5488 hi vits-piper-hi_IN-rohan-medium
82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427 all sherpa-onnx-supertonic-3-tts-int8-2026-05-11
50487d9c95fdf2191f31d2588569381063ba1591dcd4c7d4bdd30f12b2191714 de vits-piper-de_DE-thorsten-medium
4e55e6c7ba21700b6fb71e9544e1615bb348f74114799d23395826fdb33ee6f7 de vits-piper-de_DE-thorsten_emotional-medium
71cbf6b7f646ab74f3c51336151abef41e6c54467ac929ffdb19ed706a07dd7b es vits-piper-es_AR-daniela-high
b30a7a83df0518f0ee1c7039506648cade99f1f9b498fc49ed2ced2e2536bb5a es vits-piper-es_ES-sharvard-medium
c60cf7bc853eb01a875fba0756523fecf9d9f46c763b19785d223fc981fb4fb6 es vits-piper-es_MX-ald-medium
ec33fb689c248fe64810aab564cba97babf0f506672cfd404928d46e751a4721 es vits-piper-es_MX-claude-high
375909aa30842b3a4efa10b1beb1d761af792960ae6873b4d53889f96c66195b fr vits-piper-fr_FR-siwis-medium
e9830a331a16f6cc5ef3116a287065e015d3495c3f56b974889a266da7f89a7f fr vits-piper-fr_FR-upmc-medium
LIST
