"""Writes the parts that every page of the website shares: head, header, footer, and the sitemap.
python tools/site.py   Run it after changing a title, the menu, style.css or a script; the text of a page is edited in docs/<page>.html itself."""
import hashlib, json, os, re
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = R + '/docs/'
URL = 'https://shubhjaiswal408.github.io/wakeword-maker/'
REPO = 'https://github.com/Shubhjaiswal408/wakeword-maker'
FORM = 'https://docs.google.com/forms/d/e/1FAIpQLSdnXNWKQdScZnSy_R2mYFOt2a5v3dgMzQVxz3-cjQXXjF7orA/viewform'
HELPER = re.search(r"HELPER = '(.*?)'", open(D + 'app.js').read())[1]
PAGES = {
    'index.html': ('Waketlist: a wake word for your ESP32', 'Type a word, try it with your own microphone and download a free library for Arduino and ESP-IDF. It works on the board, without internet.'),
    'guide.html': ('Guide: install a wake word on an ESP32 | Waketlist', 'How to wire an INMP441 microphone, add the library in the Arduino IDE or ESP-IDF, use it in your code, and fix common problems.'),
    'results.html': ('Test results | Waketlist', 'How well Waketlist hears its wake words, how often it wakes up by mistake, and how it compares with WakeNet.'),
    'contact.html': ('Contact | Waketlist', 'Ask a question, report a problem or tell us how your wake word works.'),
    'privacy.html': ('Privacy | Waketlist', 'What Waketlist knows about you: your voice stays on your device, there are no cookies and no visitor counter.'),
    'terms.html': ('Terms | Waketlist', 'The rules for using Waketlist and the libraries it makes: free, early, and for non-commercial projects for now.'),
    '404.html': ('Page not found | Waketlist', 'This page does not exist.')}
MENU = [('./#ready', 'Ready words'), ('guide.html', 'Guide'), ('results.html', 'Test results'), ('contact.html', 'Contact')]
mark = re.sub(r'<metadata>.*?</metadata>', '', open(D + 'wordmark.svg').read(), flags=re.S)  # the file keeps its signature, the drawing in the header is only shapes
mark = re.sub(r'\s*\n\s*', '', re.sub(r'<svg [^>]*viewBox="([^"]*)"[^>]*>', r'<svg class="wordmark" viewBox="\1" aria-hidden="true">', mark))
WORDMARK = mark.replace('fill="#1c2633" ', '').replace('fill="#f5b80f"', 'class="spot"')


def base(page): return '/wakeword-maker/' if page == '404.html' else ''


def version(f): return f'{f}?v={hashlib.sha256(open(D + f, "rb").read()).hexdigest()[:8]}'


def head(page):
    title, text = PAGES[page]
    root, url, app = base(page), URL + ('' if page == 'index.html' else page), page == 'index.html'
    csp = ("default-src 'none'; script-src 'self'" + (" 'wasm-unsafe-eval'" if app else '') + "; style-src 'self'; font-src 'self'; img-src 'self' data:; manifest-src 'self'; "
           + (f"connect-src https://api.github.com https://raw.githubusercontent.com {HELPER}; " if app else '') + "base-uri 'none'; form-action 'none'")
    out = [f'<title>{title}</title>', f'<meta name="description" content="{text}">']
    if page == '404.html':
        out += ['<meta name="robots" content="noindex">']
    else:
        out += ['<meta property="og:type" content="website">', '<meta property="og:site_name" content="Waketlist">', f'<meta property="og:title" content="{title}">',
                f'<meta property="og:description" content="{text}">', f'<meta property="og:url" content="{url}">', f'<meta property="og:image" content="{URL}share.png">',
                '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">', '<meta property="og:image:alt" content="Waketlist. Make a wake word for your ESP32.">',
                '<meta name="twitter:card" content="summary_large_image">', f'<link rel="canonical" href="{url}">']
    out += ['<meta name="theme-color" content="#ffffff">', f'<meta http-equiv="Content-Security-Policy" content="{csp}">', '<meta name="referrer" content="strict-origin-when-cross-origin">',
            f'<link rel="icon" href="{root}icon.svg" type="image/svg+xml">', f'<link rel="apple-touch-icon" href="{root}touch-icon.png">', f'<link rel="manifest" href="{root}site.webmanifest">',
            f'<link rel="preload" href="{root}fonts/archivo.woff2" as="font" type="font/woff2" crossorigin>',
            f'<script src="{root}{version("theme.js")}"></script>', f'<link rel="stylesheet" href="{root}{version("style.css")}">']
    if app:
        about = {'@context': 'https://schema.org', '@type': 'SoftwareApplication', 'name': 'Waketlist', 'url': URL, 'description': text, 'image': URL + 'share.png',
                 'applicationCategory': 'DeveloperApplication', 'operatingSystem': 'Arduino, ESP-IDF', 'isAccessibleForFree': True,
                 'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'INR'}, 'author': {'@type': 'Person', 'name': 'Shubh Jaiswal'}}
        out.append(f'<script type="application/ld+json">{json.dumps(about)}</script>')
    return '\n'.join(out)


def top(page):
    root = base(page)
    def link(to, text):
        to = to[2:] if page == 'index.html' and to.startswith('./#') else (root + to[2:] if root and to.startswith('./') else root + to)
        return f'<a href="{to}"' + (' aria-current="page"' if to == page else '') + f'>{text}</a>'
    return f'''<a class="skip" href="#main">Skip to the content</a>
<header class="top">
  <a class="brand" href="{root or './'}" aria-label="Waketlist, home">{WORDMARK}</a>
  <nav id="nav" aria-label="Main">{''.join(link(*m) for m in MENU)}</nav>
  <button type="button" id="dark" aria-label="Dark mode" aria-pressed="false" title="Dark mode"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor"/></svg></button>
  <button type="button" id="menu" aria-label="Menu" aria-expanded="false" aria-controls="nav"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
</header>'''


def foot(page):
    root = base(page)
    links = [(root + 'guide.html', 'Guide'), (root + 'results.html', 'Test results'), (root + 'contact.html', 'Contact'), (FORM, 'Give feedback'), (REPO, 'Source code'),
             (REPO + '#credits-and-licences', 'Credits and licences'), (root + 'privacy.html', 'Privacy'), (root + 'terms.html', 'Terms')]
    return ('<footer>\n  <p><b>Waketlist</b> is an early, independent project by Shubh Jaiswal, not affiliated with Espressif. Built on LiveKit WakeWord.</p>\n  <nav aria-label="More">'
            + ''.join(f'<a href="{a}"' + (' target="_blank" rel="noopener"' if a == FORM else '') + f'>{b}</a>' for a, b in links) + '</nav>\n</footer>')


if __name__ == '__main__':
    for page in PAGES:
        s = open(D + page).read()
        for name, fill in (('head', head), ('top', top), ('foot', foot)):
            s, n = re.subn(rf'<!--{name}-->.*?<!--/{name}-->', lambda m: f'<!--{name}-->\n{fill(page)}\n<!--/{name}-->', s, flags=re.S)
            assert n == 1, (page, name)
        s = re.sub(r'src="(app|try)\.js[^"]*"', lambda m: f'src="{version(m[1] + ".js")}"', s)
        open(D + page, 'w').write(s)
    with open(D + 'sitemap.xml', 'w') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + ''.join(f'  <url><loc>{URL}{"" if p == "index.html" else p}</loc></url>\n' for p in PAGES if p != '404.html') + '</urlset>\n')
    with open(D + 'robots.txt', 'w') as f: f.write(f'User-agent: *\nAllow: /\nSitemap: {URL}sitemap.xml\n')
    with open(D + 'site.webmanifest', 'w') as f:
        json.dump(dict(name='Waketlist', short_name='Waketlist', description=PAGES['index.html'][1], start_url='./', scope='./', display='browser', background_color='#ffffff', theme_color='#ffffff',
                       icons=[dict(src=f'icon-{n}.png', sizes=f'{n}x{n}', type='image/png') for n in (192, 512)]), f, indent=1)
