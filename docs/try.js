'use strict';
/* The library's own engine, compiled for the browser, listening through the visitor's microphone. Nothing is sent anywhere. */
const STEP = 1280, RATE = 16000, SHOWN = 90, LOW = -9, HIGH = 10;
const TAP = URL.createObjectURL(new Blob([`registerProcessor('tap', class extends AudioWorkletProcessor { process(i) { if (i[0][0]) this.port.postMessage(i[0][0].slice()); return true; } })`], { type: 'text/javascript' }));
const engines = new Map(), canvas = $('trace'), pen = canvas.getContext('2d');
let live = null, turn = 0, scores = [], marks = [], hits = 0;

async function engine(name) {
  if (!engines.has(name)) {
    const r = await fetch(`${RAW}${name}.wasm`); if (!r.ok) throw new Error('missing');
    const { instance: { exports: e } } = await WebAssembly.instantiate(await r.arrayBuffer(), {});
    e._initialize?.(); if (!e.start()) throw new Error('memory');
    engines.set(name, e);
  }
  return engines.get(name);
}

/* any microphone rate -> 16 kHz, with a filter so that high sounds do not fold back */
function resampler(from, out) {
  const ratio = from / RATE, wide = Math.max(1, ratio), half = Math.ceil(16 * wide), FINE = 256, table = new Float32Array(16 * FINE + 2);
  for (let i = 0; i < 16 * FINE; i++) { const x = i / FINE, y = Math.PI * x * .94; table[i] = (y ? Math.sin(y) / y : 1) * .94 * (.5 + .5 * Math.cos(Math.PI * x / 16)); }
  let buf = new Float32Array(half), at = half;
  return block => {
    const b = new Float32Array(buf.length + block.length); b.set(buf); b.set(block, buf.length);
    for (; at + half < b.length; at += ratio) {
      const mid = Math.floor(at); let s = 0;
      for (let k = mid - half + 1; k <= mid + half; k++) s += (b[k] || 0) * table[Math.min(table.length - 1, Math.abs(k - at) / wide * FINE | 0)];
      out(s / wide);
    }
    const drop = Math.max(0, Math.floor(at) - half); buf = b.slice(drop); at -= drop;
  };
}

function draw() {
  const w = canvas.clientWidth, h = canvas.clientHeight, d = devicePixelRatio || 1; if (!w) return;
  if (canvas.width !== Math.round(w * d) || canvas.height !== Math.round(h * d)) { canvas.width = Math.round(w * d); canvas.height = Math.round(h * d); }
  pen.setTransform(d, 0, 0, d, 0, 0); pen.clearRect(0, 0, w, h);
  const y = s => h - 6 - (Math.min(HIGH, Math.max(LOW, s)) - LOW) / (HIGH - LOW) * (h - 12), gap = w / SHOWN, line = y(live ? live.limit(level) : [1.9, .7, -.2][level]);
  for (let i = 0; i < SHOWN; i++) {
    const s = scores[scores.length - SHOWN + i], x = i * gap, top = s === undefined ? h - 8 : Math.min(h - 8, y(s));
    pen.fillStyle = s === undefined ? '#343a80' : top <= line ? '#ffc94d' : '#8d95d8'; pen.beginPath(); pen.roundRect(x + gap * .18, top, gap * .64, h - top, 2); pen.fill();
    if (marks[marks.length - SHOWN + i]) { pen.fillStyle = '#ff6f59'; pen.beginPath(); pen.arc(x + gap / 2, Math.max(7, top - 11), 5, 0, 7); pen.fill(); }
  }
  pen.strokeStyle = '#fff'; pen.lineWidth = 1.5; pen.setLineDash([6, 5]); pen.beginPath(); pen.moveTo(0, line); pen.lineTo(w, line); pen.stroke(); pen.setLineDash([]);
}

function status(text, note) { $('heard').textContent = text; if (note !== undefined) $('trynote').textContent = note; }
function stop(text = 'Not listening', note) {
  turn++; if (live) { live.stream.getTracks().forEach(t => t.stop()); live.audio.close(); live = null; }
  $('listen').textContent = 'Start listening'; $('listen').disabled = false; $('try').classList.remove('hit'); status(text, note); draw();
}

async function start() {
  const name = $('tryword').value, word = ready.get(name), mine = ++turn; if (!word) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode || !window.WebAssembly) return status('Not possible here', 'This browser cannot use the microphone. Try a current Chrome, Edge, Firefox or Safari.');
  $('listen').disabled = true; $('listen').textContent = 'Getting ready'; status('Getting ready', 'Your browser may ask for permission to use the microphone.');
  let stream, audio;
  const quit = () => { stream?.getTracks().forEach(t => t.stop()); audio?.close(); };
  try {
    audio = new AudioContext();                    // made inside the click, otherwise Safari keeps it silent
    const loading = engine(name); loading.catch(() => {});
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
    const e = await loading; await audio.audioWorklet.addModule(TAP); await audio.resume();
    if (mine !== turn) return quit();
    const tap = new AudioWorkletNode(audio, 'tap', { numberOfOutputs: 0 }), pcm = new Int16Array(STEP); let n = 0, hold = 0, dcIn = 0, dcOut = 0, silent = 0;
    e.start(); scores = []; marks = []; hits = 0; $('count').textContent = '';
    const push = resampler(audio.sampleRate, v => {
      const x = v * 32768, y = x - dcIn + .995 * dcOut; dcIn = x; dcOut = y;       // the same steps as on the board
      pcm[n++] = Math.max(-32767, Math.min(32767, y)); if (n < STEP) return; n = 0;
      let peak = 0; for (const p of pcm) peak = Math.max(peak, Math.abs(p));
      new Int16Array(e.memory.buffer, e.pcm(), STEP).set(pcm); const s = e.step(); let hit = false;
      if (hold) { if (--hold === 12) { $('try').classList.remove('hit'); status('Listening'); } } else if (s >= e.limit(level)) {
        hit = true; hold = 25; hits++; $('try').classList.add('hit'); status(`Heard "${word}"`); $('count').textContent = hits === 1 ? '1 time' : `${hits} times`;
      }
      silent = peak < 60 ? silent + 1 : 0;
      if (silent === 40) $('trynote').textContent = 'No sound is coming in. Check which microphone your browser uses.'; else if (!silent && $('trynote').textContent.startsWith('No sound')) $('trynote').textContent = `Say "${word}".`;
      scores.push(s); marks.push(hit); if (scores.length > SHOWN) { scores.shift(); marks.shift(); } draw();
    });
    tap.port.onmessage = m => { if (mine === turn) push(m.data); };
    audio.createMediaStreamSource(stream).connect(tap);
    stream.getTracks()[0].onended = () => mine === turn && stop('Stopped', 'The microphone was disconnected.');
    live = { stream, audio, limit: i => e.limit(i) };
    $('listen').disabled = false; $('listen').textContent = 'Stop'; status('Listening', `Say "${word}". Then talk about something else and see that it stays quiet.`); draw();
  } catch (x) {
    quit(); if (mine !== turn) return;
    stop('Could not start', x.name === 'NotAllowedError' ? 'The microphone is blocked. Allow it with the icon in the address bar, then try again.' : x.name === 'NotFoundError' ? 'No microphone was found on this device.' : x.message === 'missing' ? 'This word has no browser version yet. The Arduino library still works.' : 'Something went wrong. Check your internet and the microphone, then try again.');
  }
}

$('listen').onclick = () => live ? stop() : start();
$('tryword').onchange = () => { if (live) { stop(); start(); } };
window.onLevel = draw;
window.onWords = () => {
  const s = $('tryword'), old = s.value, list = [...ready].filter(([n]) => web.has(n)).sort((a, b) => a[1].localeCompare(b[1]));
  if (!list.length) return s.replaceChildren(el('option', { value: '' }, 'No words loaded'));
  s.replaceChildren(...list.map(([n, w]) => el('option', { value: n }, w))); if (web.has(old)) s.value = old;
};
function tryWord(name) { if (live) stop(); $('tryword').value = name; code(ready.get(name)); $('try').scrollIntoView(); $('listen').focus({ preventScroll: true }); }
addEventListener('resize', draw); draw();
