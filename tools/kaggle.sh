#!/bin/bash
# One experiment of tools/lab.py on a Kaggle notebook with a graphics card.   bash tools/kaggle.sh jarvis/gpu/0+1 ...
set -e; cd "$(dirname "$0")/.."
pip install -q cmudict sherpa-onnx==1.12.40 soundfile librosa safetensors > /dev/null
sed 's/^pip install.*//' setup.sh > /tmp/voices.sh; cp /tmp/voices.sh ./voices.sh; bash voices.sh
[ -d base ] || git clone -q --depth 1 -b data https://github.com/Shubhjaiswal408/wakeword-maker base
if ! ls base/tr_c22s00_* > /dev/null 2>&1; then
  python3 - <<'P'
import json, urllib.request
from concurrent.futures import ThreadPoolExecutor
u = 'https://api.github.com/repos/Shubhjaiswal408/wakeword-maker/releases/tags/sounds-1'
a = json.load(urllib.request.urlopen(u))['assets']
get = lambda x: urllib.request.urlretrieve(x['browser_download_url'], 'base/' + x['name'])
with ThreadPoolExecutor(8) as e: list(e.map(get, a))
print(len(a), 'files')
P
fi
mkdir -p out; for i in "$@"; do python tools/lab.py "$i"; done
