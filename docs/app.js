'use strict';
const REPO = 'Shubhjaiswal408/wakeword-maker';
const HELPER = 'https://wakeword-helper.jaiswalshubh408.workers.dev';   // helper/worker.js; empty = visitors send the request with their own GitHub account
const FEEDBACK = 'https://docs.google.com/forms/d/e/1FAIpQLSdnXNWKQdScZnSy_R2mYFOt2a5v3dgMzQVxz3-cjQXXjF7orA/viewform';
const API = `https://api.github.com/repos/${REPO}/`, RAW = `https://raw.githubusercontent.com/${REPO}/main/libraries/`;
const STAGES = [['start', 'Getting a computer ready'], ['voices', 'Hundreds of voices say it'], ['mix', 'Adding rooms, noise and chatter'], ['train', 'Learning your word'], ['test', 'Taking the test']];
const COMMON = new Set('hello hey okay yes no stop start music alarm light lights computer phone open close the and what time today please thanks'.split(' '));
const $ = id => document.getElementById(id), body = document.body, input = $('word'), panel = $('panel'), hint = $('hint');
const store = { get() { try { const j = JSON.parse(localStorage.getItem('ww')); return j && typeof j.word === 'string' && j.sent > 0 ? j : null; } catch { return null; } }, set(v) { try { v ? localStorage.setItem('ww', JSON.stringify(v)) : localStorage.removeItem('ww'); } catch {} },
  tool() { try { return +(localStorage.getItem('ww-tool') === '1'); } catch { return 0; } }, setTool(i) { try { localStorage.setItem('ww-tool', i); } catch {} } };
const LEVELS = [['Strict', 'Fewest mistakes. You may have to say it twice.'], ['Normal', 'The best start for most rooms.'], ['Sensitive', 'Hears more, also from far away, and makes more mistakes.']];
let level = 1, wanted = '', shown = '', lastReady = null; const reports = new Map(), web = new Set();
let ready = new Map(), listed = false, job = store.get(), timer = 0, lastPoll = 0;

/* Places where a visitor counter could listen. Nothing listens today and nothing is sent; the privacy page must change before that does. */
const track = name => dispatchEvent(new CustomEvent('waketlist', { detail: name }));
addEventListener('click', e => { if (e.target.closest?.('a[href$=".zip"]')) track('download'); });

/* ---------- words ---------- */
const tidy = s => s.trim().replace(/\s+/g, ' ');
const plain = s => tidy(s).replace(/['’]/g, '').toLowerCase().normalize('NFC');
// Other languages: the same rules as wwm/scripts.py. A word of another language travels as "hi: ...".
const TONGUES = { en: 'English', hi: 'Hindi', es: 'Spanish', de: 'German', fr: 'French' }, SPOKEN = { en: 'en-US', hi: 'hi-IN', es: 'es-MX', de: 'de-DE', fr: 'fr-FR' };
const EXAMPLE = { en: 'hey nova', hi: 'नमस्ते रोबो', es: 'hola robot', de: 'hallo computer', fr: 'salut robot' };
const zip = (a, b) => Object.fromEntries([...a].map((c, i) => [c, b.split(' ')[i]]));
const CONSONANT = zip('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ', 'k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l');
const VOWEL = zip('अआइईउऊऋएऐओऔऑऍ', 'a a i i u u ri e ai o au o e'), SIGN = zip('ािीुूृेैोौॉॅ', 'a i i u u ri e ai o au o e'), NUKTA = zip('कखगजडढफ', 'k kh g z r rh f');
function roman(p) {
  return p.replace(/ß/g, 'ss').replace(/œ/g, 'oe').replace(/æ/g, 'ae').replace(/ø/g, 'o').normalize('NFD').split(' ').map(w => {
    let s = '';
    for (let i = 0; i < w.length;) {
      const c = w[i++];
      if (CONSONANT[c]) {
        let t = CONSONANT[c];
        if (w[i] === '\u093c') { t = NUKTA[c] || t; i++; }
        if (SIGN[w[i]]) t += SIGN[w[i++]]; else if (w[i] === '\u094d') i++; else if (i < w.length) t += 'a';
        s += t;
      } else if (VOWEL[c]) s += VOWEL[c]; else if (c === '\u0902' || c === '\u0901') s += 'n'; else if (c >= 'a' && c <= 'z') s += c;
    }
    return s;
  }).filter(Boolean).join(' ');
}
// Short forms are said letter by letter: the same rule as wwm/letters.py
const KNOWN = new Set('abc ac ai api ar asmr atm atv ble cctv ceo cfo cia cio cto cpu cv diy dna ecg eeg emg esp ev faq fbi fpga gpio gps gpu hdmi hq hr hvac ibm id iit imu ios ip iq isp iss kfc led lcd mcu nba nyc obs os pov rfid sos suv ufo ui uk upi url usa usb uv ux vip vr xyz'.split(' ')), NOVOWEL = new Set('mr mrs ms dr st mt ft jr sr vs nth hm hmm mm mmm sh shh shhh brr brrr psst pst tsk pfft'.split(' '));
const short = w => KNOWN.has(w) || w.length > 1 && w.length < 6 && !/[aeiouy]/.test(w) && !NOVOWEL.has(w);
const letters = w => plain(w).split(' ').map(x => short(x) ? x.toUpperCase().split('').join(' ') : x).join(' ');
const times = n => n === 1 ? 'once' : `${n} times`;
const split = w => { const m = /^([a-z]{2}): (.*)$/.exec(w); return m ? [m[1], m[2]] : ['en', w]; }, bare = w => split(w)[1];
const full = s => $('lang').value === 'en' ? plain(s) : `${$('lang').value}: ${plain(s)}`;
const libName = w => { const [l, p] = split(tidy(w)); return (l === 'en' ? plain(p) : `${roman(plain(p))} ${TONGUES[l].toLowerCase()}`).split(' ').map(x => x[0].toUpperCase() + x.slice(1)).join('') + '_WakeWord'; };
const syllables = w => plain(w).split(' ').reduce((n, x) => n + Math.max(1, (x.replace(/e$/, '').match(/[aeiouy]+/g) || []).length), 0);
function judge(raw) {
  const w = tidy(raw), p = plain(raw);
  if (!w) return { ok: false, text: '' };
  const l = $('lang').value, bad = l === 'en' ? /[^A-Za-z'’ ]/ : l === 'hi' ? /[^\u0901-\u0903\u0905-\u0939\u093c\u093e-\u094d\u0950\u0958-\u095f ]/ : /[^a-zßà-öø-ÿœ'’ ]/i;
  if (bad.test(w.normalize('NFC'))) return { ok: false, text: l === 'hi' ? 'Write it in Hindi letters, for example नमस्ते रोबो. No numbers or signs.' : l === 'en' && /[\u0900-\u097f]/.test(w) ? 'For a Hindi word, choose Hindi as the language.' : `Use ${TONGUES[l]} letters only, no numbers or signs.` };
  if (roman(p).replace(/ /g, '').length < 3) return { ok: false, text: 'A bit longer, please. At least 3 letters.' };
  if (p.split(' ').length > 3) return { ok: false, text: 'Three words at most.' };
  if (ready.has(libName(full(w)))) return { ok: true, have: true, text: 'This one is already made. You can have it right now.' };
  if (l !== 'en') { const k = (roman(p).match(/[aeiouy]+/g) || []).length; return { ok: true, text: k < 3 ? 'Very short words cause mistakes. Two words together work better.' : `Good. Learning a ${TONGUES[l]} word takes a little longer than an English one.` }; }
  if (p.split(' ').some(short)) return { ok: true, text: `We will say it as "${letters(p)}", letter by letter. Should it be one word? Write it the way it sounds.` };
  const n = syllables(w), hey = p.startsWith('hey ') ? `hey ${p.slice(4)} one` : `hey ${p}`;
  if (p.split(' ').every(x => COMMON.has(x)) && !/^(hey|hello|okay) (computer|phone)$/.test(p)) return { ok: true, text: `People say "${p}" all day, so the chip may wake up by mistake. A rarer word is better.` };
  if (!p.includes(' ')) return { ok: true, text: `One word alone often fails our test. "${hey}" has a much better chance.` };
  if (n < 3) return { ok: true, text: `Fine, but short. A longer name causes fewer mistakes.` };
  return { ok: true, text: 'Good pick. Long enough to be clear.' };
}

function mood(m) { body.dataset.mood = m; }
function say(w) { if (!w || !window.speechSynthesis) return; speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance($('lang').value === 'en' ? letters(w) : w); u.lang = SPOKEN[$('lang').value]; speechSynthesis.speak(u); }

/* ---------- small helpers ---------- */
function el(tag, attrs, ...kids) { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs || {})) k in e && k !== 'list' ? e[k] = v : e.setAttribute(k, v); e.append(...kids.filter(k => k != null && k !== false)); return e; }
async function get(url) { const r = await fetch(url, { headers: url.startsWith(API) ? { Accept: 'application/vnd.github+json' } : {} }); if (!r.ok) throw Object.assign(new Error('HTTP ' + r.status), { status: r.status }); return r.json(); }
function show(...kids) { panel.replaceChildren(...kids.filter(Boolean)); panel.hidden = false; hint.textContent = ''; body.classList.add('open-panel'); }
const TOOLS = ['Arduino IDE', 'ESP-IDF']; let tool = store.tool();
function code(w) {
  shown = w || '';
  const c = w ? libName(w) : 'HeyNova_WakeWord', p = w ? plain(bare(w)) : 'hey nova', set = level === 1 ? '' : `  wake.setSensitivity(${c}::${LEVELS[level][0].toUpperCase()});\n`, how = $('how'), b = t => el('b', {}, t);
  if (tool) {
    $('code').textContent = `#include <stdio.h>\n#include "${c}.h"\n\nstatic ${c} wake;\n\nextern "C" void app_main() {\n  wake.begin();\n${set}  // SCK, WS, SD (old ESP32: 26, 25, 33)\n  wake.startMic(4, 5, 6);\n\n  while (true) {\n    if (wake.heard()) {\n      printf("Heard ${p}!\\n");\n      // your code here\n    }\n    vTaskDelay(pdMS_TO_TICKS(10));\n  }\n}`;
    how.replaceChildren('Unzip the library into the ', b('components'), ' folder of your project and add ', b(c), ' to REQUIRES in main/CMakeLists.txt. Use this code as main.cpp. A complete project is in the ZIP under ', b('extras'), '. Works with ESP-IDF 5.1 or newer.');
  } else {
    $('code').textContent = `#include <${c}.h>\n\n${c} wake;\n\nvoid setup() {\n  Serial.begin(115200);\n  wake.begin();\n${set}  // SCK, WS, SD (old ESP32: 26, 25, 33)\n  wake.startMic(4, 5, 6);\n}\n\nvoid loop() {\n  if (wake.heard()) {\n    Serial.println("Heard ${p}!");\n    // your code here\n  }\n  delay(10);\n}`;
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
  mood('awake'); if (web.has(name)) { wanted = name; window.pickWord?.(name); } $('go').textContent = 'Get it now'; code(w); let r = reports.get(name);
  const stats = el('div'), fill = () => {
    if (!r) return;
    const dl = el('dl', { className: 'stats' });
    for (const [k, v] of Object.entries(r.heard)) dl.append(el('div', {}, el('dt', {}, `Heard, ${k}`), el('dd', {}, `${Math.round(v[level])}%`)));
    dl.append(el('div', {}, el('dt', {}, `Woke up by mistake in ${r.hours.toFixed(1)} hours of talking`), el('dd', {}, times(r.wrong[level]))));
    if (r.fresh && level === 1) dl.append(el('div', {}, el('dt', {}, `In ${r.fresh.hours.toFixed(1)} more hours it never met before`), el('dd', {}, times(r.fresh.wrong))));
    if (r.local) dl.append(el('div', {}, el('dt', {}, `In ${r.local.hours.toFixed(1)} hours of ${TONGUES[r.lang]} talking it never met before`), el('dd', {}, times(r.local.wrong[level]))));
    stats.replaceChildren(dl, el('p', { className: 'small' }, r.source ? `Tested with ${r.source}.` : 'Tested with computer voices. Real people can score lower.'), ...(r.warnings || []).map(t => el('p', { className: 'small' }, t)));
  };
  const seg = el('div', { className: 'seg', role: 'radiogroup', 'aria-label': 'Sensitivity' }); fillSeg(seg); fill(); lastReady = fill;
  const link = el('button', { type: 'button', className: 'plainbtn', onclick: async () => { try { await navigator.clipboard.writeText(`${location.origin}${location.pathname}?word=${encodeURIComponent(bare(w))}${split(w)[0] === 'en' ? '' : '&lang=' + split(w)[0]}`); link.textContent = 'Link copied'; } catch { link.textContent = 'Copying is blocked here'; } } }, 'Copy link');
  show(el('h2', {}, `"${bare(w)}" is ready`), seg, stats,
    el('div', { className: 'row' }, el('a', { className: 'dl', href: `${RAW}${name}.zip` }, 'Download the library'), web.has(name) && el('button', { type: 'button', className: 'dl second', onclick: () => tryWord(name) }, 'Try it here')),
    el('div', { className: 'row under' }, el('a', { href: '#board' }, 'How to install it'), link, el('a', { href: FEEDBACK, target: '_blank', rel: 'noopener' }, 'Tell us how it went')));
  if (!r) { r = await report(name); fill(); }
}
async function report(name) { if (!reports.has(name)) try { reports.set(name, await get(`${RAW}${name}.json`)); } catch {} return reports.get(name); }

/* ---------- a request on GitHub ---------- */
function issueUrl(w) { return `https://github.com/${REPO}/issues/new?` + new URLSearchParams({ title: `Wake word: ${w}`, body: 'Press the green button below to start. The download link appears here after 25 to 35 minutes.' }); }
function drawWait(note) {
  mood('listening');
  show(el('h2', {}, 'One more click on GitHub'), el('p', {}, `In the GitHub tab, press the green "Create" button. This page notices it and starts to follow "${bare(job.word)}".`), note && el('p', { className: 'small' }, note),
    el('div', { className: 'row' }, el('a', { className: 'dl', href: issueUrl(job.word), target: '_blank', rel: 'noopener' }, 'Open GitHub'), el('button', { type: 'button', className: 'plainbtn', onclick: cancel }, 'Choose another word')));
}
function drawWork(stage, pct, note) {
  mood('learning'); const at = Math.max(0, STAGES.findIndex(s => s[0] === stage)), min = Math.max(0, Math.round((Date.now() - job.sent) / 60000));
  const all = split(job.word)[0] === 'en' ? 32 : 36, left = Math.max(2, Math.round([all, all - 3, all - 6, all - 9 - (all - 17) * (pct || 0) / 100, 7][at]));       // from the usual times, not a promise
  show(el('h2', {}, `Learning "${bare(job.word)}"`), el('p', { className: 'left' }, `About ${left} minutes left`), el('progress', { max: all + 3, value: all + 3 - left, 'aria-label': 'Progress' }),
    el('ol', { className: 'stages' }, ...STAGES.map(([, t], i) => el('li', { className: i < at ? 'ok' : i === at ? 'on' : '' }, t))),
    el('p', { className: 'small' }, `Started ${min < 1 ? 'just now' : min + ' min ago'}. You can close this page and come back.`),
    note && el('p', { className: 'small' }, note), el('a', { href: `https://github.com/${REPO}/issues/${job.number}`, target: '_blank', rel: 'noopener' }, 'See the request on GitHub'));
}
function drawStop(title, text) { mood('asleep'); show(el('h2', {}, title), ...text.split(/\n+/).map(t => el('p', {}, t.replace(/^- /, ''))), el('div', { className: 'row' }, el('a', { href: `https://github.com/${REPO}/issues/${job.number}`, target: '_blank', rel: 'noopener' }, 'See the request on GitHub'), el('button', { type: 'button', className: 'plainbtn', onclick: cancel }, 'Choose another word'))); }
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
    if (s.stage === 'refused' || s.stage === 'failed' || s.stage === 'weak') { drawStop(s.stage === 'failed' ? 'That did not work' : s.stage === 'weak' ? 'This word did not pass the test' : 'This request was not started', c.body.slice(c.body.indexOf('-->') + 3).trim()); store.set(null); return; }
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
  try { const a = await fetch(HELPER, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ word: w }), signal: AbortSignal.timeout?.(30000) }); r = await a.json(); } catch { r = { error: 'The request could not be sent. Check your internet and try again.' }; }
  b.disabled = false; b.textContent = 'Make it';
  if (full(input.value) !== w && !r.number) return;
  if (r.ready) { ready.set(libName(w), w); drawList(); return showReady(libName(w), w); }
  if (!r.number) { hint.textContent = r.error || 'That did not work. Please try again.'; return; }
  job = { word: w, number: r.number, sent: Date.parse(r.created) }; track('make'); put(w); store.set(job); drawWork('start', 0); next(20);
}

/* ---------- list ---------- */
function put(w) { const [l, p] = split(w); $('lang').value = l; input.value = p; input.lang = l; input.placeholder = EXAMPLE[l]; }
function pick(n, w) { put(w); if (job) { job = null; store.set(null); clearTimeout(timer); } showReady(n, w); scrollTo({ top: 0 }); }
const rank = n => { const r = reports.get(n); return !r ? -2 : r.lang && r.lang !== 'en' ? -1 : Math.min(...Object.values(r.heard).map(v => v[1])); };   // the weakest room decides; other languages had an easier test
function drawList(all) {
  const l = $('list'), q = plain($('find').value); $('find').hidden = ready.size < 9; window.onWords?.();
  if (!ready.size) return l.replaceChildren(el('span', { className: 'quiet' }, listed ? 'No words yet. Yours can be the first.' : 'The list could not be loaded. Please try again later.'));
  const found = [...ready].filter(([n, w]) => w.includes(q) || n.toLowerCase().includes(q.replace(/ /g, ''))).sort((a, b) => rank(b[0]) - rank(a[0]) || a[1].localeCompare(b[1])), some = all ? found : found.slice(0, matchMedia('(max-width:640px)').matches ? 5 : 10);
  if (!found.length) return l.replaceChildren(el('span', { className: 'quiet' }, `Nobody made "${q}" yet. Type it at the top to be the first.`));
  const rows = some.map(([n, w]) => {
    const tag = el('span', { className: 'tongue' }, split(w)[0] !== 'en' ? TONGUES[split(w)[0]] : ''), cell = t => el('td', { 'data-t': t }), a = cell('Quiet room'), b = cell('Noisy or far'), c = cell('Similar phrases that woke it');
    report(n).then(r => { if (!r) return; const [first, ...rest] = Object.values(r.heard).map(v => v[1]); a.textContent = Math.round(first) + '%'; b.textContent = rest.length ? Math.round(Math.min(...rest)) + '%' : ''; const s = r.exam?.similar || r.similar; c.textContent = s ? `${s.wrong[1] ?? s.wrong} of ${s.phrases}` : 'Not tested yet'; if (r.source) tag.textContent = 'tested with real people'; });
    return el('tr', {}, el('th', { scope: 'row' }, el('button', { type: 'button', onclick: () => pick(n, w) }, bare(w), tag)), a, b, c,
      el('td', { className: 'act' }, web.has(n) && el('button', { type: 'button', className: 'plainbtn', onclick: () => tryWord(n) }, 'Try'), el('a', { href: `${RAW}${n}.zip`, 'aria-label': `Download ${bare(w)}` }, 'Download')));
  });
  l.replaceChildren(el('table', { className: 'lib' }, el('thead', {}, el('tr', {}, ...['Word', 'Quiet room', 'Noisy or far', 'Similar phrases that woke it', 'Get it'].map((t, i) => el('th', { scope: 'col' }, i < 4 ? t : el('span', { className: 'hide' }, t))))), el('tbody', {}, ...rows)));
  if (found.length > some.length) l.append(el('button', { type: 'button', className: 'plainbtn', onclick: () => drawList(true) }, `Show all ${found.length} words`));
}
$('find').addEventListener('input', () => drawList());
async function loadList() {
  try {
    for (const f of await get(RAW + 'index.json')) {
      const m = f.match(/^(\w+)_WakeWord\.(zip|wasm)$/); if (!m) continue;
      if (m[2] === 'wasm') web.add(m[1] + '_WakeWord'); else if (!ready.has(m[1] + '_WakeWord')) ready.set(m[1] + '_WakeWord', m[1].replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase());
    }
    for (const [n, w] of ready) {                 // words of other languages: the real spelling is in the report
      const t = Object.keys(TONGUES).find(k => k !== 'en' && w.endsWith(' ' + TONGUES[k].toLowerCase())); if (!t) continue;
      const r = await report(n); if (r?.lang === t) ready.set(n, `${t}: ${r.phrase}`);
    }
    window.onWords?.(); await Promise.all([...ready.keys()].map(report)); listed = true;
    for (const [n, w] of ready) { const r = reports.get(n); if (split(w)[0] === 'en' && r?.phrase && libName(r.phrase) === n) ready.set(n, plain(r.phrase)); }      // "hey x bot" cannot be read from the file name
  } catch {}
  drawList();
}

/* ---------- typing ---------- */
function update() {
  const j = judge(input.value); hint.textContent = j.text || 'Try your robot\'s name, or something nobody says by accident.';
  $('go').textContent = j.have ? 'Get it now' : 'Make it'; mood(j.ok ? 'listening' : 'asleep'); code(j.ok ? full(input.value) : '');
}
$('lang').addEventListener('change', () => { put($('lang').value === 'en' ? '' : `${$('lang').value}: `); input.dispatchEvent(new Event('input')); input.focus(); });
input.addEventListener('input', () => { if (job) { clearTimeout(timer); job = null; store.set(null); } body.classList.remove('open-panel'); panel.hidden = true; update(); });
$('say').onclick = () => say(tidy(input.value) || input.placeholder);
$('form').addEventListener('submit', e => {
  e.preventDefault(); const j = judge(input.value), w = full(input.value);
  if (!j.ok) { hint.textContent = j.text || 'Type a word first.'; return input.focus(); }
  if (j.have) return showReady(libName(w), w);
  if (HELPER) return send(w);
  job = { word: w, sent: Date.now() }; store.set(job); window.open(issueUrl(w), '_blank', 'noopener'); drawWait(); next(15);
});
$('copy').onclick = async () => { try { await navigator.clipboard.writeText($('code').textContent); $('copy').textContent = 'Copied'; } catch { $('copy').textContent = 'Select and copy'; } setTimeout(() => $('copy').textContent = 'Copy', 1600); };

$('because').textContent = HELPER ? 'No. Type the word and wait. You can make three new words a day. GitHub\'s own computers do the training for free, and the words people ask for are public there.' : 'Yes, a free GitHub account. GitHub\'s own computers do the training, and your request is what starts them.';
document.querySelectorAll('.seg:not(#tool)').forEach(fillSeg); setTool(tool); setLevel(1);
(async () => {
  update(); const s = new URLSearchParams(location.search), t = s.get('lang'), a = s.get('word'), q = a && (TONGUES[t] && t !== 'en' ? `${t}: ${plain(a)}` : plain(a)); if (q && q.length < 40) { put(q); if (!judge(input.value).ok) input.value = ''; update(); }
  if (job && Date.now() - job.sent > 108e5) { job = null; store.set(null); }        // three hours: that run is over, whatever happened to it
  if (job && !q) { put(job.word); job.number ? drawWork('start', 0) : drawWait(); poll(); }
  await loadList(); if (job && ready.has(libName(job.word))) { const w = job.word; clearTimeout(timer); job = null; store.set(null); if (!q) return showReady(libName(w), w); }
  if (q && input.value && ready.has(libName(q))) showReady(libName(q), q); else if (job && q) { put(job.word); job.number ? drawWork('start', 0) : drawWait(); poll(); } else if (!job && panel.hidden) update();
})();
