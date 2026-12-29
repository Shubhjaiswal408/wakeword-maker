"""Writes the test results (results.json, talking.json) into docs/results.html. python compare/page.py"""
import html, json, os, re

H = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(H + '/results.json'))
ROOMS = [('quiet', 'Quiet room'), ('tv10', 'TV on'), ('far', '3 m away')]
pct = lambda x: f'{int(x + .5)}%'


def plot(a, b):
    """two dots on one line from 50 to 100 percent; the numbers stand beside it"""
    x = lambda v: 3 + (max(50, v) - 50) / 50 * 94
    lo, hi = sorted((x(a), x(b)))
    return (f'<svg aria-hidden="true"><line class="axis" x1="3%" x2="97%" y1="10" y2="10"/><line class="gap" x1="{lo:.1f}%" x2="{hi:.1f}%" y1="10" y2="10"/>'
            f'<svg x="{x(b):.1f}%" overflow="visible"><rect class="wn" x="-6" y="4" width="12" height="12" rx="2"/></svg><circle class="wl" cx="{x(a):.1f}%" cy="10" r="6.5"/></svg>')


def group(g):
    rows = ''.join(f'<tr><th scope="row">{label}</th><td class="plot">{plot(g["ours"][k], g["wakenet"][k])}</td><td>{pct(g["ours"][k])}</td><td>{pct(g["wakenet"][k])}</td></tr>' for k, label in ROOMS)
    wrong = f'<tr class="wrong"><th scope="row" colspan="2">Woke up wrongly in {R["hours"]:.0f} hours of talking</th><td>{g["ours_wrong"]}</td><td>{g["wakenet_wrong"]}</td></tr>'
    return (f'<table class="duel"><caption>{html.escape(g["word"])}<span>{g["n"]} recordings of real people, against {g["model"]}</span></caption>'
            f'<thead><tr><th scope="col">Heard</th><td class="plot ends"><span>50%</span><span>100%</span></td><th scope="col">Waketlist</th><th scope="col">WakeNet</th></tr></thead><tbody>{rows}{wrong}</tbody></table>')


def more():
    rows = ''.join(f'<tr><th scope="row">{w["word"]}{" (WakeNet 10)" if w["model"].endswith("10") else ""}</th>' + ''.join(f'<td>{pct(w["ours"][k])}</td><td>{pct(w["wakenet"][k])}</td>' for k, _ in ROOMS)
                   + f'<td>{w["ours_wrong"]}</td><td>{w["wakenet_wrong"]}</td></tr>' for w in R['voices'])
    top = ''.join(f'<th scope="colgroup" colspan="2">{t}</th>' for t in ['Quiet room', 'TV on', '3 m away', 'Woke up wrongly'])
    return (f'<div class="wide" tabindex="0" role="region" aria-label="Results for more words"><table class="all"><thead><tr><td></td>{top}</tr><tr><th scope="col">Word</th>'
            + '<th scope="col">Waketlist</th><th scope="col">WakeNet</th>' * 4 + f'</tr></thead><tbody>{rows}</tbody></table></div>')


page = f'''<!-- compare -->
<section id="compare" class="block compare">
  <h2>{R["title"]}</h2>
  <p>{R["lead"]}</p>
  <p class="key"><span><i class="wl"></i>Waketlist</span><span><i class="wn"></i>WakeNet</span></p>
  <div class="duels">{"".join(group(g) for g in R["people"])}</div>
  <div class="cost">
    <h3>What each one needs</h3>
    <table><thead><tr><td></td><th scope="col">Waketlist</th><th scope="col">WakeNet 9</th></tr></thead><tbody>
      <tr><th scope="row">Share of one processor core</th><td>About 14%, estimated</td><td>7 to 13%, measured</td></tr>
      <tr><th scope="row">PSRAM</th><td>Not needed</td><td>317 KB</td></tr>
      <tr><th scope="row">Words</th><td>Any you type, in five languages</td><td>Espressif's list, in several languages</td></tr>
    </tbody></table>
    <p>For the word "Jarvis" on an ESP32-S3. Our first engine took 46% of a core on a real board. The new one needs about 30% of its instructions in Espressif's emulator, which gives the estimate. WakeNet was measured on a real board.</p>
  </div>
  <details><summary>{len({w["word"] for w in R["voices"]})} more words, spoken by computer voices</summary><p>{R["voices_note"]}</p>{more()}</details>
  <details><summary>How we tested, and what this does not show</summary><ul>{"".join(f"<li>{t}</li>" for t in R["method"])}</ul>
    <p><a href="https://github.com/Shubhjaiswal408/wakeword-maker/tree/main/compare">See the test program and every result</a></p></details>
</section>
<!-- /compare -->'''
p = H + '/../docs/results.html'
s = open(p).read()
s, n = re.subn(r'<!-- compare -->.*?<!-- /compare -->', lambda m: page, s, flags=re.S)
assert n == 1
open(p, 'w').write(s)
