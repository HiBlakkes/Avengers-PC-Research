#!/usr/bin/env python3
"""Build the swatch gallery (swatches/index.html) from swatches/swatches.json."""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "swatches" / "swatches.json"
OUT_PATH = ROOT / "swatches" / "index.html"

HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Swatch gallery — Marvel's Avengers PC Research</title>
<meta name="description" content="868 shared suit texture sets from Marvel's Avengers on PC, with previews, texture ids and tiling.">
<meta property="og:title" content="Swatch gallery — Marvel's Avengers PC Research">
<meta property="og:description" content="868 shared suit texture sets with previews, texture ids and tiling.">
<meta property="og:type" content="website">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%23b3202e'/%3E%3Ctext x='32' y='44' font-family='Arial,sans-serif' font-size='34' font-weight='800' fill='%23fff' text-anchor='middle'%3EA%3C/text%3E%3C/svg%3E">
<script>try{var t=localStorage.getItem('av-theme');if(t)document.documentElement.setAttribute('data-theme',t);}catch(e){}</script>
<style>
:root{color-scheme:light dark;--bg:light-dark(#f7f8fa,#10141c);--panel:light-dark(#fff,#161c27);--ink:light-dark(#1c2330,#e6e9f0);
--muted:light-dark(#5b6678,#9aa6b8);--line:light-dark(#e2e6ee,#273244);--accent:light-dark(#b3202e,#ff6b78)}
html[data-theme="light"]{color-scheme:light}html[data-theme="dark"]{color-scheme:dark}
.top{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 20px;background:var(--panel);border-bottom:1px solid var(--line)}
.brand{display:flex;gap:10px;align-items:center;font-weight:700;color:var(--ink);text-decoration:none;margin-right:auto}
.mark{width:26px;height:26px;border-radius:7px;background:linear-gradient(135deg,#b3202e,#5b0d16);color:#fff;display:grid;place-items:center;font-size:13px}
.btn{border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:8px;padding:6px 10px;font:600 13px/1.2 system-ui,sans-serif;text-decoration:none;cursor:pointer}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
a{color:var(--accent)}header{padding:20px 20px 4px;max-width:900px}h1{margin:0 0 6px;font-size:1.5rem}header p{margin:6px 0;color:var(--muted)}
.bar{position:sticky;top:0;z-index:2;background:var(--panel);border-block:1px solid var(--line);padding:10px 20px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
#q{flex:1 1 240px;min-width:0;padding:8px 10px;font:inherit;color:inherit;background:var(--bg);border:1px solid var(--line);border-radius:8px}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:14px;padding:16px 20px 60px}
article{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;min-width:0;scroll-margin-top:70px;content-visibility:auto;contain-intrinsic-size:auto 560px}
article:target{border-color:var(--accent)}article[hidden]{display:none}
img{width:100%;aspect-ratio:1;border-radius:6px;display:block;background:#555}
h2{font-size:1rem;margin:8px 0 2px}h2 a{text-decoration:none}.look{margin:0 0 6px}.seen{margin:0 0 6px;font-weight:600}
.meta{margin:6px 0;color:var(--muted);font-size:13px}table{border-collapse:collapse;width:100%;font-size:13px}
td,th{text-align:left;padding:3px 6px 3px 0;border-bottom:1px solid var(--line)}details{font-size:13px;margin-top:8px}
summary{cursor:pointer}li{overflow-wrap:anywhere;margin:5px 0}ul{padding-left:18px;margin:4px 0}
</style></head><body>
"""

SCRIPT = """<script>
(function(){var q=document.getElementById('q'),lo=document.getElementById('lo'),n=document.getElementById('n'),h=document.documentElement,
all=[].slice.call(document.querySelectorAll('article'));
function f(){var w=q.value.toLowerCase().split(/\\s+/).filter(Boolean),c=0;
all.forEach(function(a){if(!a._t)a._t=a.textContent.toLowerCase();
var ok=(!lo.checked||a.hasAttribute('data-l'))&&w.every(function(x){return a._t.indexOf(x)>=0;});a.hidden=!ok;if(ok)c++;});
n.textContent=c+' of '+all.length+' sets';}
document.getElementById('theme').addEventListener('click',function(){
var d=h.getAttribute('data-theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'),x=d==='dark'?'light':'dark';
h.setAttribute('data-theme',x);try{localStorage.setItem('av-theme',x);}catch(e){}});
q.addEventListener('input',f);lo.addEventListener('change',f);
window.addEventListener('hashchange',function(){q.value='';lo.checked=false;f();var t=document.getElementById(location.hash.slice(1));if(t)t.scrollIntoView();});f();})();
</script></body></html>
"""


def num(x: float) -> str:
    return f"{x:g}"


def card(s: dict) -> str:
    e = html.escape
    sid = e(s["set"])
    out = [f'<article id="{sid}"{" data-l" if s["looks_like"] else ""}>'
           f'<img loading="lazy" width="256" height="256" src="previews/{sid}.jpg" alt="Swatch set {sid} on a ball">'
           f'<h2><a href="#{sid}">{sid}</a></h2>']
    if s["looks_like"]:
        out.append(f'<p class="look">{e(s["looks_like"])}</p>')
    if s.get("seen_in_game"):
        out.append(f'<p class="seen">Seen in game: {e(s["seen_in_game"])}</p>')
    out.append("<table><tr><th>Texture id</th><th>Slot</th><th>Format</th><th>Size</th></tr>")
    for t in s["textures"]:
        out.append(f'<tr><td>{t["id"]}</td><td>{e(t["role"] or "not traced")}</td><td>{e(t["format"])}</td><td>{t["size"]}</td></tr>')
    out.append("</table>")
    tiling = ", ".join(map(num, s["tilings"])) or "none usable"
    out.append(f'<p class="meta">Tiling used by the game: {tiling}<br>{s["materials"]} materials: {e(", ".join(s["heroes"]))}</p>')
    if s["examples"]:
        out.append("<details><summary>Materials to copy from</summary><ul>")
        for x in s["examples"]:
            out.append(f'<li>{x["material"]}, {e(x["layer"])}, tiling {num(x["tiling"])} at <code>{e(x["constant"])}</code><br>{e(x["drm"])}</li>')
        out.append("</ul></details>")
    out.append("</article>")
    return "".join(out)


def main() -> None:
    sets = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    page = [
        HEAD,
        '<nav class="top" aria-label="Site"><a class="brand" href="../"><span class="mark">A</span>Avengers PC Research</a>'
        '<a class="btn" href="../">Compendium</a><button class="btn" id="theme" type="button">Light / dark</button></nav>'
        "<header><h1>Swatch gallery</h1>"
        "<p>Shared tiling textures that hero suit materials are built from. How to use them: "
        '<a href="../#ch-19-3">compendium §19.3</a>. Data: <a href="swatches.json">swatches.json</a>.</p>'
        "<p>Each ball is our own render of the set's tiles, always at the same scale. It shows the texture, not the final "
        "colour, shine or size in game. A grey ball usually means the set has no colour tile. Descriptions come from looking "
        "at the tiles, unless a card says “Seen in game”.</p></header>",
        '<div class="bar"><input id="q" type="search" aria-label="Filter swatches" '
        'placeholder="Filter: leather, twill, knit, hawkeye, 85458, S0033">'
        '<label><input type="checkbox" id="lo"> Described only</label><span id="n" role="status"></span></div><main>',
        *(card(s) for s in sets),
        "</main>",
        SCRIPT,
    ]
    OUT_PATH.write_text("\n".join(page), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(sets)} sets)")


if __name__ == "__main__":
    main()
