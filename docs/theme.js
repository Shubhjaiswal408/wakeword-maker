'use strict';
/* Every page: light or dark before the first paint, the phone menu, and a clear message if something breaks. */
{
  const root = document.documentElement, dark = matchMedia('(prefers-color-scheme: dark)'); let saved = null;
  try { saved = localStorage.getItem('ww-theme'); } catch {}
  const paint = () => {
    const t = saved === 'dark' || saved === 'light' ? saved : dark.matches ? 'dark' : 'light'; root.dataset.theme = t;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', t === 'dark' ? '#12181f' : '#ffffff');
    document.getElementById('dark')?.setAttribute('aria-pressed', t === 'dark'); dispatchEvent(new Event('themechange'));
  };
  root.classList.add('js'); paint(); dark.addEventListener?.('change', paint);

  let told = false;
  addEventListener('error', e => {                 // errors of other people's browser extensions are not ours to report
    if (told || !(e.target instanceof HTMLScriptElement || e.filename?.startsWith(location.origin))) return; told = true;
    const p = document.createElement('p'), a = document.createElement('a'); p.className = 'oops'; p.setAttribute('role', 'alert'); a.href = 'contact.html'; a.textContent = 'tell us';
    p.append('Something on this page broke. Reload it. If that does not help, ', a, '.'); (document.querySelector('main') || root).prepend(p);
  }, true);

  addEventListener('DOMContentLoaded', () => {
    const b = document.getElementById('dark'), m = document.getElementById('menu'), nav = document.getElementById('nav'); if (!m) return; paint();
    const open = v => { m.setAttribute('aria-expanded', v); nav.classList.toggle('open', v); };
    b.onclick = () => { saved = root.dataset.theme === 'dark' ? 'light' : 'dark'; try { localStorage.setItem('ww-theme', saved); } catch {} paint(); };
    m.onclick = () => open(m.getAttribute('aria-expanded') !== 'true'); nav.onclick = e => e.target.closest('a') && open(false);
    addEventListener('keydown', e => { if (e.key === 'Escape' && nav.classList.contains('open')) { open(false); m.focus(); } });
    addEventListener('click', e => { if (!e.target.closest('.top')) open(false); });
  });
}
