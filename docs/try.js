'use strict';
/* The library's own engine, compiled for the browser, listening through the visitor's microphone. Nothing is sent anywhere. */
const STEP = 1280, RATE = 16000, SHOWN = 90, LOW = -9, HIGH = 16;
const TAP = 'tap.js';
const engines = new Map(), canvas = $('trace'), pen = canvas.getContext('2d');
/* the example on the display: real scores of the hey nova library while two computer voices say it */
const SAMPLE = [-9.4,-9.2,-9,-8.8,-10.2,-12,-11.9,-11.5,-9.4,-9,-9.4,-4.4,-4.4,7.4,8.8,9.2,9.1,9,8.6,8.3,6.8,4.6,3.5,1.8,-1.4,-4.2,-9.2,-10.4,-11.7,-12.5,-12,-12.4,-11.4,-10.4,-9.7,-9.4,-9.1,-9.5,-9.2,-9.2,-9.2,-9.3,-9.4,-9.5,-9.5,-9.3,-9.1,-9.2,-9.3,-9.2,-9,-8.8,-8.9,-10.9,-11.3,-11.7,-10.6,-10,-10.7,-10.2,-9.5,-11,-11.1,-5.5,-4.4,-4.4,3.4,5.1,5.4,5.3,5.4,5.1,5.1,4.2,2,0.9,-1.6,-3.2,-6,-7.8,-8.6,-9.6,-9.6,-9.4,-9.9,-9.7,-9.4,-9.1,-8.9,-8.5], SAMPLE_LIMIT = [2.82,0.04,-3.80];
let demo = 0, live = null, turn = 0, scores = [], marks = [], hits = 0, test = null;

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

let ink = {}; const colours = () => { const s = getComputedStyle(document.documentElement); for (const k of ['ink', 'soft', 'line', 'mute', 'amber']) ink[k] = s.getPropertyValue('--' + k).trim(); };
colours(); addEventListener('themechange', () => { colours(); draw(); });
function draw() {
  const w = canvas.clientWidth, h = canvas.clientHeight, d = devicePixelRatio || 1; if (!w) return;
  if (canvas.width !== Math.round(w * d) || canvas.height !== Math.round(h * d)) { canvas.width = Math.round(w * d); canvas.height = Math.round(h * d); }
  pen.setTransform(d, 0, 0, d, 0, 0); pen.clearRect(0, 0, w, h);
  const y = s => h - 8 - (Math.min(HIGH, Math.max(LOW, s)) - LOW) / (HIGH - LOW) * (h - 30), left = 66, gap = (w - left) / SHOWN, line = y(live ? live.limit(level) : demo ? SAMPLE_LIMIT[level] : [6, 3.2, 2.2][level]);
  pen.strokeStyle = ink.line; pen.lineWidth = 1; for (let k = 0; k < 5; k++) { const g = Math.round(22 + k * (h - 30) / 4) + .5; pen.beginPath(); pen.moveTo(left, g); pen.lineTo(w, g); pen.stroke(); }
  for (let i = 0; i < SHOWN; i++) {
    const s = scores[scores.length - SHOWN + i], x = left + i * gap, top = s === undefined ? h - 9 : Math.min(h - 10, y(s)); if (s === undefined) continue;
    pen.fillStyle = top <= line ? ink.ink : ink.mute; pen.fillRect(x + gap * .2, top, gap * .6, h - 8 - top);
    if (marks[marks.length - SHOWN + i]) { pen.fillStyle = ink.amber; pen.strokeStyle = ink.ink; pen.lineWidth = 1; pen.beginPath(); pen.arc(x + gap / 2, Math.max(7, top - 11), 5, 0, 7); pen.fill(); pen.stroke(); }
  }
  pen.strokeStyle = ink.ink; pen.lineWidth = 1; pen.setLineDash([4, 4]); pen.beginPath(); pen.moveTo(left, line); pen.lineTo(w, line); pen.stroke(); pen.setLineDash([]);
  pen.font = '13px Archivo, sans-serif'; pen.fillStyle = ink.soft; pen.fillText('Wakes up', 0, line - 7); pen.fillText('Ignores', 0, line + 17);
}

function status(text, note) { $('heard').textContent = text; if (note !== undefined) $('trynote').textContent = note; }
function stop(text = 'Not listening', note) {
  turn++; if (live) { live.stream.getTracks().forEach(t => t.stop()); live.audio.close(); live = null; }
  test = null; $('listen').textContent = 'Start listening'; $('listen').disabled = $('test10').disabled = false; $('test10').textContent = '10-times test'; $('try').classList.remove('hit'); status(text, note); draw();
}

async function start(ten) {
  endDemo(); const name = $('tryword').value, word = ready.has(name) && bare(ready.get(name)), mine = ++turn; if (!word) return status('No word to try', 'The list of words could not be loaded. Check your internet and reload the page.');
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode || !window.WebAssembly) return status('Not possible here', 'This browser cannot use the microphone. Try a current Chrome, Edge, Firefox or Safari.');
  $('listen').disabled = $('test10').disabled = true; $('listen').textContent = 'Getting ready'; pips([]); status('Getting ready', 'Your browser may ask for permission to use the microphone.');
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
      if (hold) { if (--hold === 12) { $('try').classList.remove('hit'); if (!test) status('Listening'); } } else if (s >= e.limit(level)) {
        hit = true; hold = 25; hits++; $('try').classList.add('hit'); status(`Heard "${word}"`); if (!test) $('count').textContent = hits === 1 ? '1 time' : `${hits} times`;
      }
      if (test) round(hit, word);
      silent = peak < 60 ? silent + 1 : 0;
      if (silent === 40) $('trynote').textContent = 'No sound is coming in. Check which microphone your browser uses.'; else if (!silent && !test && $('trynote').textContent.startsWith('No sound')) $('trynote').textContent = `Say "${word}".`;
      scores.push(s); marks.push(hit); if (scores.length > SHOWN) { scores.shift(); marks.shift(); } draw();
    });
    tap.port.onmessage = m => { if (mine === turn) push(m.data); };
    audio.createMediaStreamSource(stream).connect(tap);
    stream.getTracks()[0].onended = () => mine === turn && stop('Stopped', 'The microphone was disconnected.');
    live = { stream, audio, limit: i => e.limit(i) };
    track('microphone'); $('listen').disabled = $('test10').disabled = false; $('listen').textContent = 'Stop'; if (ten) begin(word); else status('Listening', `Say "${word}". Then talk about something else and see that it stays quiet.`); draw();
  } catch (x) {
    quit(); if (mine !== turn) return;
    stop('Could not start', x.name === 'NotAllowedError' ? 'The microphone is blocked. Allow it with the icon in the address bar, then try again.' : x.name === 'NotFoundError' ? 'No microphone was found on this device.' : x.name === 'NotReadableError' ? 'Another program is using the microphone. Close it, then try again.' : x.message === 'missing' ? 'This word has no browser version yet. The Arduino library still works.' : 'Something went wrong. Check your internet and the microphone, then try again.');
  }
}

/* ---------- the 10-times test: ten turns of four seconds, "say it now" at the start of each ---------- */
const TURN = 50, SAY = 34;
function pips(done, now) { $('ten').replaceChildren(...Array.from({ length: 10 }, (_, i) => el('li', { className: i < done.length ? (done[i] ? 'yes' : 'no') : i === now ? 'now' : '' }, el('span', { className: 'hide' }, i < done.length ? (done[i] ? 'heard' : 'missed') : i === now ? 'now' : 'to come')))); }
function begin(word) { test = { at: -1, step: TURN - 25, done: [], heard: false }; hits = 0; $('count').textContent = ''; $('test10').textContent = 'Stop the test'; pips([]); status('Get ready', `Each time the display says so, say "${word}" once in your normal voice.`); }
function round(hit, word) {
  const t = test; if (hit && t.at >= 0) { t.heard = true; status('Heard it'); }
  if (++t.step < TURN) { if (t.step === SAY && t.at >= 0 && !t.heard) status('Wait'); return; }
  if (t.at >= 0) t.done.push(t.heard);
  if (t.done.length === 10) return end(word);
  t.at++; t.step = 0; t.heard = false; pips(t.done, t.at); $('count').textContent = `${t.at + 1} of 10`; status('Say it now', `Say "${word}" once.`);
}
function end(word) {
  const done = test.done, n = done.filter(Boolean).length, strict = level < 2; track('ten-times'); stop(`Heard ${n} of 10`); pips(done); $('count').textContent = '';
  $('trynote').replaceChildren(n >= 9 ? 'That works well. ' : n >= 7 ? 'Good. Closer to the microphone it may do better. ' : n ? strict ? 'Too few. Try the Sensitive setting, or stand closer. ' : 'Too few. Another word may suit you better. ' : 'It never heard you. Check which microphone your browser uses. ', el('a', { href: FEEDBACK, target: '_blank', rel: 'noopener' }, 'Send us this result'), ', it takes a minute.');
}

$('test10').onclick = () => { if (test) return stop('Test stopped', 'Start again whenever you like.'), pips([]); const w = ready.get($('tryword').value); live ? begin(bare(w)) : start(true); };
$('listen').onclick = () => { pips([]); live ? stop() : start(); };
$('tryword').onchange = () => { chosen = true; code(ready.get($('tryword').value)); if (live) { stop(); start(); } };
let chosen = false;
window.pickWord = n => { chosen = true; if (live && $('tryword').value !== n) stop(); $('tryword').value = n; };
window.onLevel = () => { if (demo) markDemo(); draw(); };
window.onWords = () => {
  const s = $('tryword'), old = s.value, list = [...ready].filter(([n]) => web.has(n)).sort((a, b) => a[1].localeCompare(b[1]));
  if (!list.length) return s.replaceChildren(el('option', { value: '' }, 'No words loaded'));
  s.replaceChildren(...list.map(([n, w]) => el('option', { value: n }, bare(w)))); s.value = web.has(old) && chosen ? old : web.has(wanted) ? wanted : web.has('HeyNova_WakeWord') ? 'HeyNova_WakeWord' : list[0][0];
};
function tryWord(name) { endDemo(); if (live) stop(); pips([]); pickWord(name); status('Not listening', `Start, then say "${bare(ready.get(name))}".`); code(ready.get(name)); $('try').scrollIntoView(); $('listen').focus({ preventScroll: true }); }

/* ---------- the example: plays once when the display comes into view ---------- */
function markDemo() { let hold = 0; marks = scores.map(s => { if (hold) { hold--; return false; } if (s >= SAMPLE_LIMIT[level]) { hold = 25; return true; } return false; }); }
function showDemo(n) {
  scores = SAMPLE.slice(0, n); markDemo(); const last = marks.lastIndexOf(true), awake = n < SAMPLE.length && last >= 0 && n - last < 14;
  $('try').classList.toggle('hit', awake); $('count').textContent = awake ? 'Wakes up' : ''; draw();
}
function endDemo() { if (!demo) return; clearInterval(demo); demo = 0; scores = []; marks = []; $('count').textContent = ''; $('try').classList.remove('hit'); draw(); }
function playDemo() {
  if (live || turn || demo) return;
  status('Example: "hey nova"', 'Two computer voices say it. Each time a bar crosses the line, the board wakes up. Now try it with your own voice.');
  let n = matchMedia('(prefers-reduced-motion: reduce)').matches ? SAMPLE.length : 0;
  demo = setInterval(() => { if (n < SAMPLE.length) showDemo(++n); else clearInterval(demo); }, 80); showDemo(n);
}
addEventListener('resize', draw); draw(); pips([]); onWords();
new IntersectionObserver((seen, o) => { if (seen.some(x => x.isIntersecting)) { o.disconnect(); playDemo(); } }, { threshold: .6 }).observe(canvas);
