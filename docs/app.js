'use strict';
const REPO = 'Shubhjaiswal408/wakeword-maker';
const HELPER = '';   // address of helper/worker.js; empty = visitors send the request with their own GitHub account
const API = `https://api.github.com/repos/${REPO}/`, RAW = `https://raw.githubusercontent.com/${REPO}/main/libraries/`;
const STAGES = [['start', 'Getting a computer ready'], ['voices', 'Hundreds of voices say it'], ['mix', 'Adding rooms, noise and chatter'], ['train', 'Learning your word'], ['test', 'Taking the test']];
const COMMON = new Set('hello hey okay yes no stop start music alarm light lights computer phone open close the and what time today please thanks'.split(' '));
const $ = id => document.getElementById(id), body = document.body, input = $('word'), panel = $('panel'), hint = $('hint');
const store = { get() { try { return JSON.parse(localStorage.getItem('ww')); } catch { return null; } }, set(v) { try { v ? localStorage.setItem('ww', JSON.stringify(v)) : localStorage.removeItem('ww'); } catch {} } };
let ready = new Map(), listed = false, job = store.get(), timer = 0, lastPoll = 0;

/* ---------- words ---------- */
const tidy = s => s.trim().replace(/\s+/g, ' ');
const plain = s => tidy(s).replace(/['’]/g, '').toLowerCase();
const libName = w => plain(w).split(' ').map(x => x[0].toUpperCase() + x.slice(1)).join('') + '_WakeWord';
const syllables = w => plain(w).split(' ').reduce((n, x) => n + Math.max(1, (x.replace(/e$/, '').match(/[aeiouy]+/g) || []).length), 0);
function judge(raw) {
  const w = tidy(raw), p = plain(raw);
  if (!w) return { ok: false, text: '' };
  if (/[^A-Za-z'’ ]/.test(w)) return { ok: false, text: 'Use English letters only, no numbers or signs.' };
  if (p.replace(/ /g, '').length < 3) return { ok: false, text: 'A bit longer, please. At least 3 letters.' };
  if (p.split(' ').length > 3) return { ok: false, text: 'Three words at most.' };
  if (ready.has(libName(w))) return { ok: true, have: true, text: 'This one is already made. You can have it right now.' };
  const n = syllables(w), hey = p.startsWith('hey ') ? `hey ${p.slice(4)} one` : `hey ${p}`;
  if (p.split(' ').every(x => COMMON.has(x))) return { ok: true, text: `People say "${p}" all day, so the chip may wake up by mistake. A rarer word is better.` };
  if (n < 2) return { ok: true, text: `Very short words cause mistakes. Try "${hey}".` };
  if (n === 2) return { ok: true, text: `Fine. "${hey}" would be safer, longer words cause fewer mistakes.` };
  return { ok: true, text: 'Good pick. Long enough to be clear.' };
}

/* ---------- the chip ---------- */
function mood(m) { body.dataset.mood = m; body.dataset.sky = m === 'awake' ? 'day' : m === 'learning' ? 'dawn' : 'night'; document.querySelector('meta[name=theme-color]').content = { night: '#171b45', dawn: '#2b2a72', day: '#7cc8f8' }[body.dataset.sky]; }
const pads = document.querySelector('.pads');
for (let i = 0; i < 9; i++) for (const x of [28, 270]) { const r = document.createElementNS('http://www.w3.org/2000/svg', 'rect'); Object.entries({ x, y: 142 + i * 22, width: 22, height: 10, rx: 2 }).forEach(([k, v]) => r.setAttribute(k, v)); pads.append(r); }
addEventListener('pointermove', e => {
  const b = $('chip').getBoundingClientRect(), dx = e.clientX - b.x - b.width / 2, dy = e.clientY - b.y - b.height * .58, d = Math.hypot(dx, dy) || 1, r = Math.min(8, d / 30);
  document.querySelector('.pupils').style.transform = `translate(${dx / d * r}px,${dy / d * r}px)`;
}, { passive: true });
function ring() {
  if (matchMedia('(prefers-reduced-motion:reduce)').matches || document.querySelectorAll('#rings i').length > 8) return;
  const s = document.querySelector('.stage').getBoundingClientRect(), a = input.getBoundingClientRect(), b = $('chip').getBoundingClientRect(), i = document.createElement('i');
  const x = Math.min(a.right - 70, a.left + 30 + input.value.length * 15), y = a.top + a.height / 2;
  i.style.left = x - s.left + 'px'; i.style.top = y - s.top + 'px'; i.style.setProperty('--dx', b.left + b.width / 2 - x + 'px'); i.style.setProperty('--dy', b.top + b.height * .58 - y + 'px');
  i.onanimationend = () => i.remove(); $('rings').append(i);
}
function say(w) { if (!w || !window.speechSynthesis) return; speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(w); u.lang = 'en-US'; speechSynthesis.speak(u); for (let i = 0; i < 4; i++) setTimeout(ring, i * 160); }

/* ---------- small helpers ---------- */
function el(tag, attrs, ...kids) { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs || {})) k in e && k !== 'list' ? e[k] = v : e.setAttribute(k, v); e.append(...kids.filter(k => k != null)); return e; }
async function get(url) { const r = await fetch(url, { headers: url.startsWith(API) ? { Accept: 'application/vnd.github+json' } : {} }); if (!r.ok) throw Object.assign(new Error('HTTP ' + r.status), { status: r.status }); return r.json(); }
function show(...kids) { panel.replaceChildren(...kids.filter(Boolean)); panel.hidden = false; hint.textContent = ''; body.classList.add('open-panel'); }
function code(w) {
  const c = w ? libName(w) : 'HeyNova_WakeWord', p = w ? plain(w) : 'hey nova';
  $('code').textContent = `#include <${c}.h>\n\n${c} wake;\n\nvoid setup() {\n  Serial.begin(115200);\n  wake.begin();\n  wake.startMic(4, 5, 6);   // SCK, WS, SD\n}\n\nvoid loop() {\n  if (wake.heard()) {\n    Serial.println("Heard ${p}!");\n    // your code here\n  }\n  delay(10);\n}`;
}

/* ---------- a finished word ---------- */
async function showReady(name, w) {
  mood('awake'); $('tag').textContent = w; code(w); let r = null;
  const draw = () => {
    const kids = [el('h2', {}, `"${w}" is ready`)];
    if (r) {
      const dl = el('dl', { className: 'stats' });
      for (const [k, v] of Object.entries(r.heard)) dl.append(el('div', {}, el('dt', {}, `Heard, ${k}`), el('dd', {}, `${Math.round(v[1])}%`)));
      dl.append(el('div', {}, el('dt', {}, `Woke up by mistake in ${r.hours.toFixed(1)} hours of talking`), el('dd', {}, `${r.wrong[1]} times`)));
      kids.push(dl, el('p', { className: 'small' }, r.source ? `Tested with ${r.source}, at the normal setting.` : 'Tested with computer voices, at the normal setting. Real people can score lower.'));
      for (const t of r.warnings || []) kids.push(el('p', { className: 'small' }, t));
    }
    kids.push(el('div', { className: 'row' }, el('a', { className: 'dl', href: `${RAW}${name}.zip` }, 'Download the library'), el('a', { href: '#board' }, 'How to install it')));
    show(...kids);
  };
  draw();
  try { r = await get(`${RAW}${name}.json`); if ($('tag').textContent === w) draw(); } catch {}
}

/* ---------- a request on GitHub ---------- */
function issueUrl(w) { return `https://github.com/${REPO}/issues/new?` + new URLSearchParams({ title: `Wake word: ${w}`, body: 'Press the green button below to start. The download link appears here after about 15 minutes.' }); }
function drawWait(note) {
  mood('listening'); $('tag').textContent = job.word;
  show(el('h2', {}, 'One more click on GitHub'), el('p', {}, `In the GitHub tab, press the green "Create" button. This page notices it and starts to follow "${job.word}".`), note && el('p', { className: 'small' }, note),
    el('div', { className: 'row' }, el('a', { className: 'dl', href: issueUrl(job.word), target: '_blank', rel: 'noopener' }, 'Open GitHub'), el('button', { type: 'button', className: 'plainbtn', onclick: cancel }, 'Choose another word')));
}
function drawWork(stage, pct, note) {
  mood('learning'); $('tag').textContent = job.word; const at = Math.max(0, STAGES.findIndex(s => s[0] === stage)), min = Math.max(0, Math.round((Date.now() - job.sent) / 60000));
  show(el('h2', {}, `Learning "${job.word}"`), el('p', {}, `Started ${min < 1 ? 'just now' : min + ' min ago'}. It usually takes about 15 minutes. You can close this page and come back.`),
    el('ol', { className: 'stages' }, ...STAGES.map(([, t], i) => el('li', { className: i < at ? 'ok' : i === at ? 'on' : '' }, t, el('span', {}, i === at && pct ? pct + '%' : '')))),
    note && el('p', { className: 'small' }, note), el('a', { href: `https://github.com/${REPO}/issues/${job.number}`, target: '_blank', rel: 'noopener' }, 'See the request on GitHub'));
}
function drawStop(title, text) { mood('asleep'); show(el('h2', {}, title), el('p', {}, text), el('div', { className: 'row' }, el('a', { href: `https://github.com/${REPO}/issues/${job.number}`, target: '_blank', rel: 'noopener' }, 'See the request on GitHub'), el('button', { type: 'button', className: 'plainbtn', onclick: cancel }, 'Choose another word'))); }
function cancel() { clearTimeout(timer); job = null; store.set(null); body.classList.remove('open-panel'); panel.hidden = true; input.value = ''; update(); input.focus(); }
function next(s) { clearTimeout(timer); timer = setTimeout(poll, s * 1000); }
async function poll() {
  clearTimeout(timer); if (!job) return; const mine = job; lastPoll = Date.now();
  try {
    if (!job.number) {
      const all = await get(API + 'issues?state=all&per_page=50&sort=created&direction=desc'); if (job !== mine) return;
      const hit = all.find(i => !i.pull_request && plain(i.title.replace(/^\s*wake word\s*:/i, '')) === plain(job.word) && Date.parse(i.created_at) > job.sent - 120000);
      if (!hit) { if (Date.now() - job.sent > 864e5) return cancel(); drawWait(); return next(Date.now() - job.sent < 180000 ? 15 : 90); }
      job.number = hit.number; job.sent = Date.parse(hit.created_at); store.set(job);
    }
    const c = (await get(`${API}issues/${job.number}/comments?per_page=100`)).filter(x => x.user.type === 'Bot' && x.body.startsWith('<!-- ww ')).pop(); if (job !== mine) return;
    if (!c) { drawWork('start', 0); return next(30); }
    const s = JSON.parse(c.body.slice(8, c.body.indexOf(' -->')));
    if (s.stage === 'done') { const w = job.word; job = null; store.set(null); ready.set(libName(w), plain(w)); drawList(); return showReady(libName(w), w); }
    if (s.stage === 'refused' || s.stage === 'failed') { drawStop(s.stage === 'failed' ? 'That did not work' : 'This request was not started', c.body.slice(c.body.indexOf('-->') + 3).trim()); store.set(null); return; }
    drawWork(s.stage, s.pct); next(75);
  } catch (e) {
    if (job !== mine) return;
    const note = e.status === 403 || e.status === 429 ? 'GitHub asks this page to slow down. Your request is not affected, the next check is in a few minutes.' : 'GitHub could not be reached just now. Trying again soon.';
    job.number ? drawWork('start', 0, note) : drawWait(note); next(300);
  }
}
document.addEventListener('visibilitychange', () => { if (!document.hidden && job && Date.now() - lastPoll > 12000) poll(); });

async function send(w) {                          // no account needed: the helper opens the request
  const b = $('go'); b.disabled = true; b.textContent = 'Sending'; let r;
  try { const a = await fetch(HELPER, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ word: w }) }); r = await a.json(); } catch { r = { error: 'The request could not be sent. Check your internet and try again.' }; }
  b.disabled = false; b.textContent = 'Make my library';
  if (plain(input.value) !== w && !r.number) return;
  if (r.ready) { ready.set(libName(w), w); drawList(); return showReady(libName(w), w); }
  if (!r.number) { hint.textContent = r.error || 'That did not work. Please try again.'; return; }
  job = { word: w, number: r.number, sent: Date.parse(r.created) }; input.value = w; store.set(job); drawWork('start', 0); next(20);
}

/* ---------- list ---------- */
function drawList() {
  const l = $('list'); if (!ready.size) return l.replaceChildren(el('span', { className: 'quiet' }, listed ? 'No words yet. Yours can be the first.' : 'The list could not be loaded. Please try again later.'));
  l.replaceChildren(...[...ready].sort((a, b) => a[1].localeCompare(b[1])).map(([n, w]) => el('button', { type: 'button', onclick: () => { input.value = w; if (job) { job = null; store.set(null); clearTimeout(timer); } showReady(n, w); scrollTo({ top: 0 });  } }, w)));
}
async function loadList() {
  try { for (const f of await get(API + 'contents/libraries')) { const m = f.name.match(/^(\w+)_WakeWord\.zip$/); if (m) ready.set(m[1] + '_WakeWord', m[1].replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase()); } listed = true; } catch {}
  drawList();
}

/* ---------- typing ---------- */
function update() {
  const j = judge(input.value); hint.textContent = j.text || 'Try your robot\'s name, or something nobody says by accident.';
  $('go').textContent = j.have ? 'Get it now' : 'Make my library'; $('tag').textContent = j.ok ? tidy(input.value) : ''; mood(j.ok ? 'listening' : 'asleep'); code(j.ok ? input.value : '');
}
input.addEventListener('input', () => { if (job) { clearTimeout(timer); job = null; store.set(null); } body.classList.remove('open-panel'); panel.hidden = true; update(); ring(); });
$('say').onclick = () => say(tidy(input.value) || input.placeholder);
$('form').addEventListener('submit', e => {
  e.preventDefault(); const j = judge(input.value), w = plain(input.value);
  if (!j.ok) { hint.textContent = j.text || 'Type a word first.'; return input.focus(); }
  if (j.have) return showReady(libName(w), w);
  if (HELPER) return send(w);
  job = { word: w, sent: Date.now() }; store.set(job); window.open(issueUrl(w), '_blank', 'noopener'); drawWait(); next(15);
});
$('copy').onclick = async () => { try { await navigator.clipboard.writeText($('code').textContent); $('copy').textContent = 'Copied'; } catch { $('copy').textContent = 'Select and copy'; } setTimeout(() => $('copy').textContent = 'Copy', 1600); };

if (HELPER) { $('why').textContent = 'Do I need an account?'; $('because').textContent = 'No. Type the word and wait. GitHub\'s own computers do the training for free. The words people ask for are public, but not who asked. You can make three new words a day.'; }
$('repo').href = `https://github.com/${REPO}`;
(async () => {
  update(); const q = new URLSearchParams(location.search).get('word'); if (q && judge(q).ok) { input.value = tidy(q); update(); }
  if (job) { input.value = job.word; job.number ? drawWork('start', 0) : drawWait(); poll(); }
  await loadList(); if (q && !job && ready.has(libName(q))) showReady(libName(q), plain(q)); else if (!job && panel.hidden) update();
})();
