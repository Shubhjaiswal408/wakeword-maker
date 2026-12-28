'use strict';
const REPO = 'Shubhjaiswal408/wakeword-maker';
const HELPER = 'https://wakeword-helper.jaiswalshubh408.workers.dev';   // helper/worker.js; empty = visitors send the request with their own GitHub account
const API = `https://api.github.com/repos/${REPO}/`, RAW = `https://raw.githubusercontent.com/${REPO}/main/libraries/`;
const STAGES = [['start', 'Getting a computer ready'], ['voices', 'Hundreds of voices say it'], ['mix', 'Adding rooms, noise and chatter'], ['train', 'Learning your word'], ['test', 'Taking the test']];
const COMMON = new Set('hello hey okay yes no stop start music alarm light lights computer phone open close the and what time today please thanks'.split(' '));
const $ = id => document.getElementById(id), body = document.body, input = $('word'), panel = $('panel'), hint = $('hint');
const store = { get() { try { return JSON.parse(localStorage.getItem('ww')); } catch { return null; } }, set(v) { try { v ? localStorage.setItem('ww', JSON.stringify(v)) : localStorage.removeItem('ww'); } catch {} },
  tool() { try { return +(localStorage.getItem('ww-tool') === '1'); } catch { return 0; } }, setTool(i) { try { localStorage.setItem('ww-tool', i); } catch {} } };
const LEVELS = [['Strict', 'Fewest mistakes. You may have to say it twice.'], ['Normal', 'The best start for most rooms.'], ['Sensitive', 'Hears more, also from far away, and makes more mistakes.']];
let level = 1, shown = '', lastReady = null; const reports = new Map(), web = new Set();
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
function el(tag, attrs, ...kids) { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs || {})) k in e && k !== 'list' ? e[k] = v : e.setAttribute(k, v); e.append(...kids.filter(k => k != null && k !== false)); return e; }
async function get(url) { const r = await fetch(url, { headers: url.startsWith(API) ? { Accept: 'application/vnd.github+json' } : {} }); if (!r.ok) throw Object.assign(new Error('HTTP ' + r.status), { status: r.status }); return r.json(); }
function show(...kids) { panel.replaceChildren(...kids.filter(Boolean)); panel.hidden = false; hint.textContent = ''; body.classList.add('open-panel'); }
const TOOLS = ['Arduino IDE', 'ESP-IDF']; let tool = store.tool();
function code(w) {
  shown = w || '';
  const c = w ? libName(w) : 'HeyNova_WakeWord', p = w ? plain(w) : 'hey nova', set = level === 1 ? '' : `  wake.setSensitivity(${c}::${LEVELS[level][0].toUpperCase()});\n`, how = $('how'), b = t => el('b', {}, t);
  if (tool) {
    $('code').textContent = `#include <stdio.h>\n#include "${c}.h"\n\nstatic ${c} wake;\n\nextern "C" void app_main() {\n  wake.begin();\n${set}  wake.startMic(4, 5, 6);   // SCK, WS, SD\n\n  while (true) {\n    if (wake.heard()) {\n      printf("Heard ${p}!\\n");\n      // your code here\n    }\n    vTaskDelay(pdMS_TO_TICKS(10));\n  }\n}`;
    how.replaceChildren('Unzip the library into the ', b('components'), ' folder of your project and add ', b(c), ' to REQUIRES in main/CMakeLists.txt. Use this code as main.cpp. A complete project is in the ZIP under ', b('extras'), '. Works with ESP-IDF 5.1 or newer.');
  } else {
    $('code').textContent = `#include <${c}.h>\n\n${c} wake;\n\nvoid setup() {\n  Serial.begin(115200);\n  wake.begin();\n${set}  wake.startMic(4, 5, 6);   // SCK, WS, SD\n}\n\nvoid loop() {\n  if (wake.heard()) {\n    Serial.println("Heard ${p}!");\n    // your code here\n  }\n  delay(10);\n}`;
    how.replaceChildren('In the Arduino IDE choose ', b('Sketch > Include Library > Add .ZIP Library'), '. Then open the ', b('Listen'), ' example, or use this code.');
  }
}

/* ---------- strict, normal, sensitive: one choice for the result, the microphone test and the code ---------- */
function choice(box, names, at, pick) {
  box.replaceChildren(...names.map((t, i) => el('button', { type: 'button', role: 'radio', 'aria-checked': i === at, tabIndex: i === at ? 0 : -1, onclick: () => pick(i),
    onkeydown: e => { const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: names.length - 1, ArrowUp: names.length - 1 }[e.key]; if (d) { e.preventDefault(); const k = (i + d) % names.length; pick(k); box.children[k].focus(); } } }, t)));
}
const fillSeg = box => choice(box, LEVELS.map(l => l[0]), level, setLevel);
function setTool(i) { tool = i; store.setTool(i); choice($('tool'), TOOLS, i, setTool); code(shown); }
function setLevel(i) {
  level = i; document.querySelectorAll('.seg:not(#tool)').forEach(b => [...b.children].forEach((x, k) => { x.setAttribute('aria-checked', k === i); x.tabIndex = k === i ? 0 : -1; }));
  document.querySelectorAll('.segnote').forEach(x => x.textContent = LEVELS[i][1]); code(shown); lastReady?.(); window.onLevel?.();
}

/* ---------- a finished word ---------- */
async function showReady(name, w) {
  mood('awake'); $('go').textContent = 'Get it now'; $('tag').textContent = w; code(w); let r = reports.get(name);
  const stats = el('div'), fill = () => {
    if (!r) return;
    const dl = el('dl', { className: 'stats' });
    for (const [k, v] of Object.entries(r.heard)) dl.append(el('div', {}, el('dt', {}, `Heard, ${k}`), el('dd', {}, `${Math.round(v[level])}%`)));
    dl.append(el('div', {}, el('dt', {}, `Woke up by mistake in ${r.hours.toFixed(1)} hours of talking`), el('dd', {}, `${r.wrong[level]} times`)));
    stats.replaceChildren(dl, el('p', { className: 'small' }, r.source ? `Tested with ${r.source}.` : 'Tested with computer voices. Real people can score lower.'), ...(r.warnings || []).map(t => el('p', { className: 'small' }, t)));
  };
  const seg = el('div', { className: 'seg', role: 'radiogroup', 'aria-label': 'Sensitivity' }); fillSeg(seg); fill(); lastReady = fill;
  const link = el('button', { type: 'button', className: 'plainbtn', onclick: async () => { try { await navigator.clipboard.writeText(`${location.origin}${location.pathname}?word=${encodeURIComponent(w)}`); link.textContent = 'Link copied'; } catch { link.textContent = 'Copying is blocked here'; } } }, 'Copy link');
  show(el('h2', {}, `"${w}" is ready`), seg, stats,
    el('div', { className: 'row' }, el('a', { className: 'dl', href: `${RAW}${name}.zip` }, 'Download the library'), web.has(name) && el('button', { type: 'button', className: 'dl second', onclick: () => tryWord(name) }, 'Try it here')),
    el('div', { className: 'row under' }, el('a', { href: '#board' }, 'How to install it'), link));
  if (!r) { r = await report(name); fill(); }
}
async function report(name) { if (!reports.has(name)) try { reports.set(name, await get(`${RAW}${name}.json`)); } catch {} return reports.get(name); }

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
    const c = (await get(`${API}issues/${job.number}/comments?per_page=100`)).filter(x => x.user.login === 'github-actions[bot]' && x.body.startsWith('<!-- ww ')).pop(); if (job !== mine) return;
    if (!c) { drawWork('start', 0); return next(30); }
    const s = JSON.parse(c.body.slice(8, c.body.indexOf(' -->')));
    if (s.stage === 'done') { const w = job.word; job = null; store.set(null); ready.set(libName(w), plain(w)); web.add(libName(w)); await loadList(); return showReady(libName(w), w); }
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
function pick(n, w) { input.value = w; if (job) { job = null; store.set(null); clearTimeout(timer); } showReady(n, w); scrollTo({ top: 0 }); }
function drawList(all) {
  const l = $('list'), q = plain($('find').value); $('find').hidden = ready.size < 9; window.onWords?.();
  if (!ready.size) return l.replaceChildren(el('span', { className: 'quiet' }, listed ? 'No words yet. Yours can be the first.' : 'The list could not be loaded. Please try again later.'));
  const found = [...ready].filter(([, w]) => w.includes(q)).sort((a, b) => a[1].localeCompare(b[1])), some = all ? found : found.slice(0, 12);
  if (!found.length) return l.replaceChildren(el('span', { className: 'quiet' }, `Nobody made "${q}" yet. Type it at the top to be the first.`));
  const rows = some.map(([n, w]) => {
    const cell = t => el('td', { 'data-t': t }), a = cell('Quiet room'), b = cell('Noisy or far'), c = cell('Tested with');
    report(n).then(r => { if (!r) return; const [first, ...rest] = Object.values(r.heard).map(v => v[1]); a.textContent = Math.round(first) + '%'; b.textContent = rest.length ? Math.round(Math.min(...rest)) + '%' : ''; c.textContent = r.source ? 'Real people' : 'Computer voices'; });
    return el('tr', {}, el('th', { scope: 'row' }, el('button', { type: 'button', onclick: () => pick(n, w) }, w)), a, b, c,
      el('td', { className: 'act' }, web.has(n) && el('button', { type: 'button', className: 'plainbtn', onclick: () => tryWord(n) }, 'Try'), el('a', { href: `${RAW}${n}.zip`, 'aria-label': `Download ${w}` }, 'Download')));
  });
  l.replaceChildren(el('table', { className: 'lib' }, el('thead', {}, el('tr', {}, ...['Word', 'Quiet room', 'Noisy or far', 'Tested with', ''].map(t => el('th', { scope: 'col' }, t)))), el('tbody', {}, ...rows)));
  if (found.length > some.length) l.append(el('button', { type: 'button', className: 'plainbtn', onclick: () => drawList(true) }, `Show all ${found.length} words`));
}
$('find').addEventListener('input', () => drawList());
async function loadList() {
  try {
    for (const f of await get(RAW + 'index.json')) {
      const m = f.match(/^(\w+)_WakeWord\.(zip|wasm)$/); if (!m) continue;
      if (m[2] === 'wasm') web.add(m[1] + '_WakeWord'); else if (!ready.has(m[1] + '_WakeWord')) ready.set(m[1] + '_WakeWord', m[1].replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase());
    }
    listed = true;
  } catch {}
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
new IntersectionObserver(([e]) => document.querySelector('.top').classList.toggle('stuck', !e.isIntersecting), { rootMargin: '-90px 0px 0px' }).observe(document.querySelector('.make'));
document.querySelector('.cta').onclick = e => { e.preventDefault(); scrollTo({ top: 0 }); input.focus({ preventScroll: true }); };
$('copy').onclick = async () => { try { await navigator.clipboard.writeText($('code').textContent); $('copy').textContent = 'Copied'; } catch { $('copy').textContent = 'Select and copy'; } setTimeout(() => $('copy').textContent = 'Copy', 1600); };

if (HELPER) { $('why').textContent = 'Do I need an account?'; $('because').textContent = 'No. Type the word and wait. GitHub\'s own computers do the training for free. The words people ask for are public, but not who asked. You can make three new words a day.'; }
const home = `https://github.com/${REPO}`; $('repo').href = $('src').href = home; $('lic').href = home + '#readme'; $('bug').href = home + '/issues/new';
document.querySelectorAll('.seg:not(#tool)').forEach(fillSeg); setTool(tool); setLevel(1);
(async () => {
  update(); const q = new URLSearchParams(location.search).get('word'); if (q && judge(q).ok) { input.value = tidy(q); update(); }
  if (job) { input.value = job.word; job.number ? drawWork('start', 0) : drawWait(); poll(); }
  await loadList(); if (q && !job && ready.has(libName(q))) showReady(libName(q), plain(q)); else if (!job && panel.hidden) update();
})();
