#!/usr/bin/env python3
"""Build the GitHub Pages site (index.html) from AVENGERS_COMPLETE_RESEARCH.md."""
from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MD_PATH = ROOT / "AVENGERS_COMPLETE_RESEARCH.md"
OUT_PATH = ROOT / "index.html"
VISION_URL = "https://github.com/HiBlakkes/VISION"
REPO_URL = "https://github.com/HiBlakkes/Avengers-PC-Research"


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def inline(text: str) -> str:
    codes: list[str] = []

    def stash(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"

    t = re.sub(r"`([^`]+)`", stash, text)
    t = esc(t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(
        r"(https?://[^\s<>)\"'\x00]+)",  # stop at quotes and code placeholders: this goes into href="..."
        r'<a href="\1" target="_blank" rel="noopener">\1</a>',
        t,
    )
    # Images and links into swatches/ only; the character sets keep quotes and tags out of the attributes.
    t = re.sub(
        r"!\[([\w ,.-]*)\]\((swatches/previews/S\d{4}\.jpg)\)",
        r'<img class="swatch" loading="lazy" width="128" height="128" src="\2" alt="\1">',
        t,
    )
    t = re.sub(r"\[([\w ,.-]+)\]\((swatches/[\w./-]*(?:#S\d{4})?)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(
        r"\x00(\d+)\x00", lambda m: "<code>" + esc(codes[int(m.group(1))]) + "</code>", t
    )
    return t


def slugify(text: str) -> str:
    text = re.sub(r"`", "", text)
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[-\s]+", "-", text).strip("-") or "section"


def render(md: str):
    lines = md.split("\n")
    body = []
    nav = []  # list of (kind, id, label, children)
    current_part = None
    overview = []
    title = None
    chapter_no = None
    used_ids = set()

    def unique_id(base: str) -> str:
        cand = base
        n = 2
        while cand in used_ids:
            cand = f"{base}-{n}"
            n += 1
        used_ids.add(cand)
        return cand

    i = 0
    nlines = len(lines)

    def is_table_start(idx: int) -> bool:
        return (
            idx + 1 < nlines
            and lines[idx].lstrip().startswith("|")
            and re.match(r"^\s*\|?[\s:-]+\|[\s:|-]*$", lines[idx + 1] or "") is not None
        )

    def is_list_start(idx: int) -> bool:
        return bool(re.match(r"^\s*(?:[-*]|\d+\.)\s+", lines[idx]))

    while i < nlines:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            i += 1
            buf = []
            while i < nlines and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            body.append(f"<pre><code{cls}>{esc(chr(10).join(buf))}</code></pre>")
            continue

        if re.match(r"^---+$", stripped):
            i += 1
            continue

        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            if level == 1:
                if text.startswith("Part "):
                    pid = unique_id("part-" + slugify(text))
                    label = text
                    current_part = {"id": pid, "label": label, "chapters": []}
                    nav.append(current_part)
                    body.append(
                        f'<div class="part-banner" id="{pid}"><span class="part-eyebrow">Part</span>'
                        f'<h1>{inline(text[len("Part "):].strip())}</h1></div>'
                    )
                else:
                    title = text
                i += 1
                continue
            if level == 2:
                cm = re.match(r"^(\d+)\.\s+(.*)$", text)
                if cm:
                    chapter_no = int(cm.group(1))
                    hid = unique_id(f"ch-{chapter_no}")
                    label = f"{chapter_no}. {cm.group(2)}"
                    entry = {"id": hid, "num": chapter_no, "label": cm.group(2)}
                    if current_part:
                        current_part["chapters"].append(entry)
                    else:
                        overview.append(entry)
                    body.append(
                        f'<h2 id="{hid}" data-chapter="{chapter_no}">'
                        f'<span class="chnum">{chapter_no}</span>{inline(cm.group(2))}'
                        f'<a class="anchor" href="#{hid}" aria-label="Link to this chapter">#</a></h2>'
                    )
                else:
                    hid = unique_id(slugify(text))
                    overview.append({"id": hid, "num": None, "label": text})
                    body.append(f'<h2 id="{hid}">{inline(text)}<a class="anchor" href="#{hid}">#</a></h2>')
                i += 1
                continue
            if level == 3:
                sm = re.match(r"^(\d+)\.(\d+)\s+(.*)$", text)
                if sm:
                    hid = unique_id(f"ch-{sm.group(1)}-{sm.group(2)}")
                else:
                    hid = unique_id(f"sec-{slugify(text)}")
                body.append(f'<h3 id="{hid}">{inline(text)}<a class="anchor" href="#{hid}">#</a></h3>')
                i += 1
                continue
            if level == 4:
                hid = unique_id(f"sec-{slugify(text)}")
                body.append(f'<h4 id="{hid}">{inline(text)}<a class="anchor" href="#{hid}">#</a></h4>')
                i += 1
                continue

        if is_table_start(i):
            header_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < nlines and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(cells)
                i += 1
            t = ['<div class="table-wrap"><table><thead><tr>']
            for c in header_cells:
                t.append(f"<th>{inline(c)}</th>")
            t.append("</tr></thead><tbody>")
            for row in rows:
                t.append("<tr>")
                for idx, c in enumerate(row):
                    if idx >= len(header_cells):
                        continue
                    t.append(f"<td>{inline(c)}</td>")
                t.append("</tr>")
            t.append("</tbody></table></div>")
            body.append("".join(t))
            continue

        if is_list_start(i):
            ordered = bool(re.match(r"^\s*\d+\.\s+", line))
            tag = "ol" if ordered else "ul"
            items = []
            while i < nlines and is_list_start(i):
                item = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", lines[i]).strip()
                items.append(item)
                i += 1
            body.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
            continue

        # paragraph
        para = [stripped]
        i += 1
        while (
            i < nlines
            and lines[i].strip()
            and not re.match(r"^(#{1,4})\s+", lines[i])
            and not lines[i].strip().startswith("```")
            and not lines[i].strip().startswith("|")
            and not is_list_start(i)
            and not re.match(r"^---+$", lines[i].strip())
        ):
            para.append(lines[i].strip())
            i += 1
        body.append(f"<p>{inline(' '.join(para))}</p>")

    html_body = "\n".join(body)
    return title or "Marvel's Avengers — Complete Research Compendium", html_body, nav, overview


def build_nav(nav, overview, has_howto: bool) -> str:
    parts = []
    if overview:
        parts.append('<div class="nav-group"><div class="nav-part">Overview</div>')
        for e in overview:
            parts.append(f'<a class="nav-ch" href="#{e["id"]}" data-target="{e["id"]}">{esc(e["label"])}</a>')
        parts.append('<a class="nav-ch" href="swatches/">Swatch gallery</a>')
        parts.append("</div>")
    for pidx, part in enumerate(nav, 1):
        roman = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"][pidx - 1] if pidx <= 10 else str(pidx)
        label = part["label"]
        label = re.sub(r"^Part\s+[IVXLCDM]+\s+—\s+", "", label)
        parts.append(
            f'<div class="nav-group"><a class="nav-part" href="#{part["id"]}">'
            f'<span class="part-roman">{roman}</span>{esc(label)}</a>'
        )
        for ch in part["chapters"]:
            parts.append(
                f'<a class="nav-ch" href="#{ch["id"]}" data-target="{ch["id"]}">'
                f'<span class="n">{ch["num"]}</span><span>{inline(ch["label"])}</span></a>'
            )
        parts.append("</div>")
    return "\n".join(parts)


CSS = r"""
:root{
  --bg:#f7f8fa; --panel:#ffffff; --ink:#1c2330; --muted:#5b6678; --line:#e2e6ee;
  --accent:#b3202e; --accent-2:#8f1622; --code-bg:#f1f3f7; --code-ink:#1f2937;
  --th-bg:#eef1f6; --chip:#f3e5e6; --chip-ink:#8f1622; --shadow:0 1px 2px rgba(16,24,40,.06);
  --sidebar-w:312px; --topbar-h:56px;
}
html[data-theme="dark"]{
  --bg:#10141c; --panel:#161c27; --ink:#e6e9f0; --muted:#9aa6b8; --line:#273244;
  --accent:#ff6b78; --accent-2:#ff8a94; --code-bg:#0d121a; --code-ink:#dbe3f0;
  --th-bg:#1c2433; --chip:#35202a; --chip-ink:#ffb3ba; --shadow:0 1px 2px rgba(0,0,0,.35);
}
*{box-sizing:border-box}
html{scroll-behavior:smooth; scroll-padding-top:calc(var(--topbar-h) + 18px)}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.62 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  -webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
code,pre,kbd{font-family:"SFMono-Regular",Consolas,"Liberation Mono",Menlo,monospace}

/* Top bar */
header.topbar{position:fixed;top:0;left:0;right:0;height:var(--topbar-h);z-index:40;background:var(--panel);
  border-bottom:1px solid var(--line);display:flex;align-items:center;gap:12px;padding:0 18px}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--ink);letter-spacing:.2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.brand:hover{text-decoration:none}
.brand .mark{width:26px;height:26px;border-radius:7px;background:linear-gradient(135deg,var(--accent),#5b0d16);color:#fff;display:grid;place-items:center;font-size:13px;font-weight:800;flex:none}
.brand .sub{font-weight:500;color:var(--muted);font-size:13px;margin-left:4px}
.top-actions{margin-left:auto;display:flex;align-items:center;gap:8px}
.btn{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--line);background:var(--panel);color:var(--ink);
  border-radius:8px;padding:6px 10px;font-size:13px;font-weight:600;cursor:pointer;line-height:1.2}
.btn:hover{text-decoration:none;border-color:var(--accent);color:var(--accent)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.primary:hover{background:var(--accent-2);color:#fff}
.icon-btn{width:34px;height:34px;padding:0;justify-content:center;font-size:15px}
#menuToggle{display:none}

/* Sidebar */
aside.sidebar{position:fixed;top:var(--topbar-h);bottom:0;left:0;width:var(--sidebar-w);background:var(--panel);
  border-right:1px solid var(--line);display:flex;flex-direction:column;z-index:30}
.side-search{padding:14px 14px 10px;border-bottom:1px solid var(--line);position:relative}
.search-field{position:relative}
.search-field input{width:100%;padding:9px 12px 9px 34px;border:1px solid var(--line);border-radius:9px;background:var(--bg);
  color:var(--ink);font-size:14px;outline:none}
.search-field input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(179,32,46,.14)}
.search-field .ico{position:absolute;left:11px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:14px;pointer-events:none}
.search-results{position:absolute;left:14px;right:14px;top:58px;max-height:62vh;overflow:auto;background:var(--panel);
  border:1px solid var(--line);border-radius:10px;box-shadow:0 14px 34px rgba(16,24,40,.18);z-index:50;display:none}
.search-results.open{display:block}
.search-results .sr-head{padding:8px 12px;font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);border-bottom:1px solid var(--line)}
.search-results a.sr{display:block;padding:9px 12px;border-bottom:1px solid var(--line);color:var(--ink);font-size:13px;line-height:1.45}
.search-results a.sr:last-child{border-bottom:0}
.search-results a.sr:hover{background:var(--bg);text-decoration:none}
.search-results .sr-path{font-size:11px;color:var(--muted);display:block;margin-bottom:2px}
.search-results mark{background:var(--chip);color:var(--chip-ink);padding:0 2px;border-radius:3px}
.search-results .sr-empty{padding:12px;color:var(--muted);font-size:13px}
nav.nav{flex:1;overflow-y:auto;padding:10px 10px 34px;scrollbar-width:thin}
.nav-group{margin-bottom:8px}
.nav-part{display:flex;align-items:center;gap:8px;padding:8px 8px 5px;font-size:11px;font-weight:800;letter-spacing:.09em;
  text-transform:uppercase;color:var(--muted)}
a.nav-part{color:var(--muted)}
a.nav-part:hover{color:var(--accent);text-decoration:none}
.part-roman{display:inline-grid;place-items:center;min-width:24px;height:20px;padding:0 5px;border-radius:5px;background:var(--chip);color:var(--chip-ink);font-size:10px;letter-spacing:.04em}
a.nav-ch{display:flex;gap:8px;padding:5px 8px;border-radius:7px;color:var(--ink);font-size:13.2px;line-height:1.35;border-left:2px solid transparent}
a.nav-ch .n{flex:none;min-width:20px;color:var(--muted);font-variant-numeric:tabular-nums;font-size:12px;padding-top:2px;text-align:right}
a.nav-ch:hover{background:var(--bg);text-decoration:none;color:var(--accent)}
a.nav-ch.active{background:var(--chip);color:var(--chip-ink);font-weight:600;border-left-color:var(--accent)}
a.nav-ch.active .n{color:var(--accent)}
.side-foot{padding:10px 14px;border-top:1px solid var(--line);font-size:11.5px;color:var(--muted);line-height:1.5}
.side-foot a{color:var(--muted);text-decoration:underline}

/* Main */
main{margin-left:var(--sidebar-w);padding:calc(var(--topbar-h) + 26px) clamp(16px,4vw,56px) 90px;max-width:calc(var(--sidebar-w) + 1060px)}
article{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:clamp(20px,3.2vw,48px);box-shadow:var(--shadow);max-width:980px}
article > p:first-of-type{font-size:1.04em}
h1,h2,h3,h4{line-height:1.25;scroll-margin-top:calc(var(--topbar-h) + 18px)}
h2{position:relative;font-size:1.62rem;margin:54px 0 14px;padding-top:24px;border-top:1px solid var(--line);letter-spacing:-.01em}
h2:first-of-type{margin-top:8px}
.chnum{display:inline-grid;place-items:center;min-width:34px;height:28px;margin-right:10px;padding:0 8px;border-radius:7px;
  background:var(--accent);color:#fff;font-size:14px;font-weight:800;vertical-align:2px;letter-spacing:0}
h3{font-size:1.2rem;margin:30px 0 8px;color:var(--ink)}
h4{font-size:1.02rem;margin:22px 0 6px}
.anchor{margin-left:8px;color:var(--muted);opacity:0;font-weight:500;text-decoration:none;font-size:.8em}
h2:hover .anchor,h3:hover .anchor,h4:hover .anchor{opacity:.75}
.anchor:hover{text-decoration:none;color:var(--accent)}
p{margin:11px 0}
ul,ol{margin:10px 0 14px;padding-left:24px}
li{margin:5px 0}
strong{font-weight:700}
code{background:var(--code-bg);color:var(--code-ink);padding:1.5px 5px;border-radius:5px;font-size:.875em;word-break:break-word}
pre{background:var(--code-bg);border:1px solid var(--line);border-radius:10px;padding:14px 16px;overflow-x:auto;margin:14px 0}
pre code{background:none;padding:0;font-size:.84em;white-space:pre;word-break:normal;line-height:1.55}
.table-wrap{overflow-x:auto;margin:14px 0 18px;border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:.9em}
th,td{padding:8px 11px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
th{background:var(--th-bg);font-weight:700;font-size:.86em;letter-spacing:.02em;white-space:nowrap}
tr:last-child td{border-bottom:0}
td code,th code{font-size:.93em}
tbody tr:nth-child(even) td{background:color-mix(in srgb, var(--bg) 42%, transparent)}
.part-banner{margin:58px 0 8px;padding:26px 26px 22px;border-radius:14px;background:linear-gradient(120deg,#7d1220,#b3202e 55%,#d0434e);color:#fff}
.part-banner:first-of-type{margin-top:6px}
.part-eyebrow{display:inline-block;font-size:11px;letter-spacing:.14em;text-transform:uppercase;opacity:.82;font-weight:700;margin-bottom:4px}
.part-banner h1{margin:0;font-size:1.75rem;letter-spacing:-.01em;color:#fff}
img.swatch{width:128px;height:128px;max-width:none;border-radius:8px;display:block}
hr{border:0;border-top:1px solid var(--line);margin:26px 0}
main footer{margin-top:22px;max-width:980px;color:var(--muted);font-size:12.5px;line-height:1.6;display:flex;flex-wrap:wrap;gap:8px 18px}

/* Back to top */
#toTop{position:fixed;right:22px;bottom:22px;width:40px;height:40px;border-radius:50%;border:1px solid var(--line);
  background:var(--panel);color:var(--ink);box-shadow:0 6px 18px rgba(16,24,40,.18);cursor:pointer;display:none;z-index:35;font-size:17px}
#toTop.show{display:block}
#toTop:hover{color:var(--accent);border-color:var(--accent)}

.scrim{display:none}
@media (max-width:1020px){
  #menuToggle{display:inline-flex}
  aside.sidebar{transform:translateX(-100%);transition:transform .22s ease;width:min(88vw,330px);box-shadow:12px 0 34px rgba(0,0,0,.25)}
  body.nav-open aside.sidebar{transform:none}
  body.nav-open .scrim{display:block;position:fixed;inset:var(--topbar-h) 0 0 0;background:rgba(10,14,22,.45);z-index:25}
  main{margin-left:0;padding:calc(var(--topbar-h) + 16px) 12px 70px}
  article{border-radius:12px;padding:18px 15px 26px}
  h2{font-size:1.38rem}
  .part-banner{padding:20px 18px;margin-top:44px}
  .part-banner h1{font-size:1.42rem}
  .brand .sub{display:none}
  .hide-sm{display:none}
}
@media print{
  header.topbar,aside.sidebar,#toTop,.anchor,.scrim{display:none!important}
  main{margin:0;padding:0;max-width:none}
  article{border:0;box-shadow:none;padding:0;max-width:none}
  .part-banner{background:#7d1220!important;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  a{color:inherit}
}
"""

JS = r"""
(function(){
  var html=document.documentElement;
  var saved=null; try{saved=localStorage.getItem('av-theme');}catch(e){}
  if(saved){html.setAttribute('data-theme',saved);}
  else if(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches){html.setAttribute('data-theme','dark');}
  var themeBtn=document.getElementById('themeToggle');
  function syncTheme(){themeBtn.textContent=(html.getAttribute('data-theme')==='dark')?'☀':'☾';themeBtn.title=(html.getAttribute('data-theme')==='dark')?'Light mode':'Dark mode';}
  syncTheme();
  themeBtn.addEventListener('click',function(){
    var next=html.getAttribute('data-theme')==='dark'?'light':'dark';
    html.setAttribute('data-theme',next);
    try{localStorage.setItem('av-theme',next);}catch(e){}
    syncTheme();
  });

  // Mobile nav
  var body=document.body, menuBtn=document.getElementById('menuToggle'), scrim=document.getElementById('scrim');
  function closeNav(){body.classList.remove('nav-open');}
  menuBtn.addEventListener('click',function(){body.classList.toggle('nav-open');});
  scrim.addEventListener('click',closeNav);
  document.querySelectorAll('aside.sidebar a').forEach(function(a){a.addEventListener('click',closeNav);});

  // Scroll spy
  var links=Array.prototype.slice.call(document.querySelectorAll('a.nav-ch[data-target]'));
  var map={}; links.forEach(function(a){map[a.getAttribute('data-target')]=a;});
  var targets=Object.keys(map).map(function(id){return document.getElementById(id);}).filter(Boolean);
  var activeId=null;
  function setActive(){
    var y=window.scrollY + 140, found=null;
    for(var i=0;i<targets.length;i++){ if(targets[i].offsetTop<=y) found=targets[i]; else break; }
    var id=found?found.id:null;
    if(id===activeId) return;
    if(activeId && map[activeId]) map[activeId].classList.remove('active');
    activeId=id;
    if(activeId && map[activeId]){
      var el=map[activeId]; el.classList.add('active');
      var nav=el.closest('nav.nav');
      if(nav){
        var r=el.getBoundingClientRect(), nr=nav.getBoundingClientRect();
        if(r.top<nr.top+20 || r.bottom>nr.bottom-20){ el.scrollIntoView({block:'center'}); }
      }
    }
  }
  var ticking=false;
  window.addEventListener('scroll',function(){ if(!ticking){ticking=true; requestAnimationFrame(function(){setActive(); ticking=false; toggleTop();});} },{passive:true});
  setActive();

  // Back to top
  var toTop=document.getElementById('toTop');
  function toggleTop(){ if(window.scrollY>700) toTop.classList.add('show'); else toTop.classList.remove('show'); }
  toTop.addEventListener('click',function(){window.scrollTo({top:0,behavior:'smooth'});});
  toggleTop();

  // Search index
  var idx=[];
  var heads=Array.prototype.slice.call(document.querySelectorAll('#article h2, #article h3, #article h4'));
  heads.forEach(function(h){
    var id=h.id; if(!id) return;
    var text=h.innerText.replace(/#\s*$/,'').replace(/\s+/g,' ').trim();
    idx.push({id:id, head:text, text:text});
  });
  var blocks=Array.prototype.slice.call(document.querySelectorAll('#article p, #article li, #article td'));
  blocks.forEach(function(el){
    var t=(el.innerText||'').replace(/\s+/g,' ').trim();
    if(t.length<4) return;
    var h=el.closest('.chapter') ? el.previousElementSibling : null;
    // nearest preceding heading
    var prev=el, heading=null;
    while(prev && !heading){ prev=prev.previousElementSibling; if(prev && /^H[234]$/.test(prev.tagName)) heading=prev; }
    if(!heading){
      var tid=null, all=document.querySelectorAll('#article h2,#article h3,#article h4');
      for(var k=0;k<all.length;k++){ if(all[k].compareDocumentPosition(el)&Node.DOCUMENT_POSITION_FOLLOWING) tid=all[k]; }
      heading=tid;
    }
    if(!heading || !heading.id) return;
    idx.push({id:heading.id, head:heading.innerText.replace(/#\s*$/,'').replace(/\s+/g,' ').trim(), text:t});
  });

  var input=document.getElementById('searchInput'), box=document.getElementById('searchResults');
  var timer=null;
  function esc(s){return s.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function snippet(text,pos,len){
    var a=Math.max(0,pos-55), b=Math.min(text.length,pos+len+95);
    return (a>0?'… ':'')+esc(text.slice(a,b))+(b<text.length?' …':'');
  }
  function runSearch(){
    var q=input.value.trim().toLowerCase();
    if(q.length<2){ box.classList.remove('open'); box.innerHTML=''; return; }
    var results=[], seen={};
    for(var i=0;i<idx.length;i++){
      var it=idx[i], t=it.text.toLowerCase(), pos=t.indexOf(q);
      if(pos<0) continue;
      var key=it.id+'|'+(it.text.length<180?it.text:it.text.slice(pos,pos+60));
      if(seen[key]) continue; seen[key]=1;
      results.push({id:it.id, head:it.head, html:snippet(it.text,pos,q.length), score:(it.head.toLowerCase().indexOf(q)>=0?0:1)});
      if(results.length>=120) break;
    }
    results.sort(function(a,b){return a.score-b.score;});
    results=results.slice(0,30);
    if(!results.length){ box.innerHTML='<div class="sr-empty">No matches for “'+esc(q)+'”.</div>'; box.classList.add('open'); return; }
    var out='<div class="sr-head">'+results.length+' result'+(results.length===1?'':'s')+'</div>';
    results.forEach(function(r){
      out+='<a class="sr" href="#'+r.id+'"><span class="sr-path">'+esc(r.head)+'</span>'+r.html.replace(new RegExp(esc(q).replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'ig'),function(m){return '<mark>'+m+'</mark>';})+'</a>';
    });
    box.innerHTML=out; box.classList.add('open');
    box.querySelectorAll('a.sr').forEach(function(a){
      a.addEventListener('click',function(){ box.classList.remove('open'); input.blur(); });
    });
  }
  input.addEventListener('input',function(){clearTimeout(timer); timer=setTimeout(runSearch,90);});
  input.addEventListener('focus',function(){ if(input.value.trim().length>=2) runSearch(); });
  input.addEventListener('keydown',function(e){
    if(e.key==='Escape'){ box.classList.remove('open'); input.blur(); }
    if(e.key==='Enter'){
      var first=box.querySelector('a.sr'); if(first){ e.preventDefault(); location.hash=first.getAttribute('href'); box.classList.remove('open'); input.blur(); }
    }
  });
  document.addEventListener('click',function(e){
    if(!e.target.closest('.side-search')) box.classList.remove('open');
  });
})();
"""


def main():
    md = MD_PATH.read_text(encoding="utf-8")
    title, body_html, nav, overview = render(md)
    nav_html = build_nav(nav, overview, False)
    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Marvel's Avengers — Complete PC Research Compendium</title>
<meta name="description" content="Complete reference for Marvel's Avengers PC data: archive encryption, file types, byte layouts, character structure, state graphs, moves, and modding recipes.">
<meta property="og:title" content="Marvel's Avengers — Complete PC Research Compendium">
<meta property="og:description" content="Archive stack, file types, byte layouts, character structure, and modding recipes for Marvel's Avengers on PC.">
<meta property="og:type" content="website">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%23b3202e'/%3E%3Ctext x='32' y='44' font-family='Arial,sans-serif' font-size='34' font-weight='800' fill='%23fff' text-anchor='middle'%3EA%3C/text%3E%3C/svg%3E">
<style>{CSS}</style>
</head>
<body>
<header class="topbar">
  <button class="btn icon-btn" id="menuToggle" aria-label="Open contents">☰</button>
  <a class="brand" href="#top"><span class="mark">A</span><span>Avengers PC Research</span><span class="sub">Complete Compendium</span></a>
  <div class="top-actions">
    <a class="btn hide-sm" href="swatches/">Swatches</a>
    <a class="btn hide-sm" href="https://github.com/HiBlakkes/VISION" target="_blank" rel="noopener">VISION ↗</a>
    <a class="btn hide-sm" href="AVENGERS_COMPLETE_RESEARCH.md">Markdown</a>
    <button class="btn icon-btn" id="themeToggle" aria-label="Toggle theme">☾</button>
  </div>
</header>
<div class="scrim" id="scrim"></div>
<aside class="sidebar">
  <div class="side-search">
    <div class="search-field">
      <span class="ico">⌕</span>
      <input id="searchInput" type="search" placeholder="Search the compendium…" autocomplete="off" spellcheck="false" aria-label="Search the compendium">
    </div>
    <div class="search-results" id="searchResults"></div>
  </div>
  <nav class="nav" aria-label="Contents">
{nav_html}
  </nav>
  <div class="side-foot">
    Data reference for the PC game (Steam 2.8.2).<br>Not affiliated with Crystal Dynamics or Marvel.
  </div>
</aside>
<main id="top">
<article id="article">
{body_html}
</article>
<footer>
  <span>Compiled 2026-12-30.</span>
  <span><a href="https://github.com/HiBlakkes/VISION" target="_blank" rel="noopener">VISION toolkit ↗</a></span>
  <span><a href="https://github.com/HiBlakkes/Avengers-PC-Research" target="_blank" rel="noopener">Source on GitHub ↗</a></span>
  <span><a href="AVENGERS_COMPLETE_RESEARCH.md">Markdown version</a></span>
  <span><a href="swatches/">Swatch gallery</a></span>
</footer>
</main>
<button id="toTop" aria-label="Back to top">↑</button>
<script>{JS}</script>
</body>
</html>
"""
    OUT_PATH.write_text(html_doc, encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(html_doc):,} bytes); {len(nav)} parts")


if __name__ == "__main__":
    main()
