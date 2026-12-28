// Lets visitors make a wake word without a GitHub account: checks the word, then opens the request on GitHub.
// Secrets (set in Cloudflare, never in this file): GITHUB_TOKEN = fine-grained token, this repository only, Issues: read and write.
const REPO = 'Shubhjaiswal408/wakeword-maker';
const SITES = ['https://shubhjaiswal408.github.io'];
const PER_VISITOR = 3, PER_DAY = 40;             // new words in 24 hours
const RUDE = /fuck|bitch|nigger|nigga|faggot|pussy|hitler|chutiy|madarch|bhench|behench|bhosd/;           // anywhere
const RUDE_WORDS = /\b(shit|cunt|whore|slut|rape|porn|penis|vagina|dick|nazi|gaand|randi|lund|lauda|harami|cock|sex)\b/;   // as a whole word, so that "grape" is fine

const LETTERS = { hi: '\u0901-\u0903\u0905-\u0939\u093c\u093e-\u094d\u0950\u0958-\u095f', es: "a-zßà-öø-ÿœ'", de: "a-zßà-öø-ÿœ'", fr: "a-zßà-öø-ÿœ'" };   // same as wwm/scripts.py
const RUDE_HI = /चूत|चुत|भोसड|मादर|लौड|लौंड|गांड|गाण्ड|गाँड|रंडी|रण्डी|हराम/;
const RUDE_MORE = /\b(puta|puto|mierda|joder|scheisse|scheiße|fotze|hure|merde|putain|salope|connard|encule|enculé|nazi|hitler)(?![a-zà-ÿ])/;

const name = w => w.split(' ').map(x => x[0].toUpperCase() + x.slice(1)).join('') + '_WakeWord';
function clean(raw) {                              // "hey nova", or "hi: ..." for another language
  const m = /^\s*([a-z]{2})\s*:(.*)$/.exec(String(raw || ''));
  if (m) {
    if (!Object.hasOwn(LETTERS, m[1])) return null;
    const p = m[2].normalize('NFC').toLowerCase().replace(/[’']/g, '').trim().replace(/\s+/g, ' ');
    return new RegExp(`^[${LETTERS[m[1]]} ]{3,30}$`).test(p) && p.split(' ').length <= 3 ? `${m[1]}: ${p}` : null;
  }
  const w = String(raw || '').trim().replace(/\s+/g, ' ');
  if (!/^[A-Za-z][A-Za-z' ]{2,29}$/.test(w) || w.split(' ').length > 3 || w.replace(/[^A-Za-z]/g, '').length < 3) return null;
  const p = w.replace(/'/g, '').toLowerCase().trim().replace(/\s+/g, ' ');
  return p.length >= 3 ? p : null;
}
async function visitor(ip, env) {                 // a code for today's visitor; the address itself is never stored
  if (ip.includes(':')) ip = ip.split(':').slice(0, 4).join(':');   // one home has many IPv6 addresses
  const e = new TextEncoder(), k = await crypto.subtle.importKey('raw', e.encode(env.GITHUB_TOKEN), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const s = await crypto.subtle.sign('HMAC', k, e.encode(new Date().toISOString().slice(0, 10) + ip));
  return [...new Uint8Array(s)].slice(0, 8).map(b => b.toString(16).padStart(2, '0')).join('');
}
export default {
  async fetch(req, env) {
    const origin = req.headers.get('Origin') || '', ok = SITES.includes(origin);
    const head = { 'Access-Control-Allow-Origin': ok ? origin : SITES[0], 'Access-Control-Allow-Headers': 'Content-Type', 'Access-Control-Allow-Methods': 'POST', Vary: 'Origin' };
    const reply = (status, body) => Response.json(body, { status, headers: head });
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: head });
    if (req.method !== 'POST' || !ok) return reply(403, { error: 'Please use the website.' });
    const gh = (path, body) => fetch(`https://api.github.com/repos/${REPO}/${path}`, { method: body ? 'POST' : 'GET', body: body && JSON.stringify(body), headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: 'application/vnd.github+json', 'User-Agent': 'wakeword-maker-helper' } });
    try {
      const text = await req.text(); if (text.length > 200) return reply(400, { error: 'That is too long.' });
      let w = null; try { w = clean(JSON.parse(text).word); } catch {}
      if (!w) return reply(400, { error: 'Use 3 to 30 letters of the chosen language and at most 3 words.' });
      if (RUDE.test(w.replace(/ /g, '')) || RUDE_WORDS.test(w) || RUDE_HI.test(w) || RUDE_MORE.test(w)) return reply(400, { error: 'Please choose a friendlier word.' });
      if (!w.includes(':')) { const have = await fetch(`https://raw.githubusercontent.com/${REPO}/main/libraries/${name(w)}.json`); if (have.ok) return reply(200, { ready: true }); }   // for other languages the build itself looks this up
      const since = new Date(Date.now() - 864e5).toISOString(), r = await gh(`issues?state=all&per_page=100&sort=created&direction=desc&since=${since}`); if (!r.ok) throw new Error('list ' + r.status);
      const today = (await r.json()).filter(i => !i.pull_request && i.created_at >= since && /^wake word:/i.test(i.title));
      const same = today.find(i => i.state === 'open' && clean(i.title.replace(/^wake word:/i, '')) === w); if (same) return reply(200, { number: same.number, created: same.created_at });
      const who = await visitor(req.headers.get('CF-Connecting-IP') || '', env);
      if (today.length >= PER_DAY) return reply(429, { error: 'Many people made words today, so the free computers are fully booked. Please try again tomorrow.' });
      if (today.filter(i => (i.body || '').includes(`visitor ${who}`)).length >= PER_VISITOR) return reply(429, { error: `You can make ${PER_VISITOR} new words a day. Please try again tomorrow.` });
      const n = await gh('issues', { title: `Wake word: ${w}`, body: `Sent from the website.\n\n<!-- visitor ${who} -->` }); if (!n.ok) throw new Error('create ' + n.status);
      const i = await n.json(); return reply(200, { number: i.number, created: i.created_at });
    } catch (e) { console.error(e.message); return reply(502, { error: 'GitHub did not answer. Please try again in a minute.' }); }
  },
};
