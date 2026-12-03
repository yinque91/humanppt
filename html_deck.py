"""Export a designed HTML deck using the local html-ppt template language.

The HTML runtime is borrowed from the MIT-licensed html-ppt-skill template:
base.css / runtime.js and the editorial design language.  Content and images
come from the HumanPPT project; no third-party deck is shipped wholesale.
"""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

from models import ASSETS

HTML_ASSETS = ASSETS / "html_ppt"


def _copy_assets(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for name in ("base.css", "style.css", "custom.css", "runtime.js", "fonts.css"):
        src = HTML_ASSETS / name
        if src.is_file():
            shutil.copyfile(src, out / name)


def _img(project, folder, out, page, index):
    raw = str(page.get("image") or "")
    if not raw:
        return ""
    if raw.startswith("@"):
        src = ASSETS / raw[1:]
    else:
        src = Path(raw)
    if not src.is_file():
        return ""
    dst = out / "media" / f"p{index + 1:02d}{src.suffix.lower()}"
    dst.parent.mkdir(exist_ok=True)
    shutil.copyfile(src, dst)
    return "media/" + dst.name


def _esc(text):
    return html.escape(str(text or ""), quote=True)


def _top(section, index, total):
    return f"""
      <div class="xw-topline"></div>
      <div class="xw-topbar">
        <div class="xw-tag"><span class="dot"></span>{_esc(section)}</div>
        <div class="xw-page">{index + 1:02d} / {total:02d}</div>
      </div>"""


def _rows(rows):
    if not rows:
        return ""
    items = "".join(
        f'<div class="hp-row"><div class="hp-row-k">{_esc(h)}</div>'
        f'<div class="hp-row-v">{_esc(b)}</div></div>'
        for h, b in rows[:4])
    return f'<div class="hp-rows">{items}</div>'


def generate(project: dict, folder: Path) -> Path:
    out = Path(folder) / "html"
    out.mkdir(parents=True, exist_ok=True)
    _copy_assets(out)
    pages = project.get("pages") or []
    total = len(pages)
    slides = []
    for i, p in enumerate(pages):
        section = p.get("section") or ""
        title = p.get("title") or ""
        lead = p.get("lead") or ""
        rows = p.get("sections") or []
        image = _img(project, folder, out, p, i)
        if i == 0:
            img = (f'<img class="hp-cover-img" src="{_esc(image)}" alt="">'
                   if image else "")
            slides.append(f"""
  <section class="slide is-active hp-cover">
    {_top(section, i, total)}
    {img}
    <div class="hp-cover-copy">
      <div class="xw-kicker">{_esc(section)}</div>
      <h1 class="xw-title">{_esc(title)}</h1>
      <p class="xw-sub">{_esc(lead)}</p>
    </div>
    <div class="xw-footer"><span>{_esc(project.get("topic",""))}</span><span>Cover</span></div>
  </section>""")
            continue
        if image:
            side = "right" if i % 2 else "left"
            slides.append(f"""
  <section class="slide hp-art hp-art-{side}">
    {_top(section, i, total)}
    <img class="hp-art-img" src="{_esc(image)}" alt="">
    <div class="hp-art-copy">
      <div class="xw-kicker">{_esc(section)}</div>
      <h2 class="xw-title-md">{_esc(title)}</h2>
      <p class="xw-sub">{_esc(lead)}</p>
      {_rows(rows)}
    </div>
    <div class="xw-footer"><span>{_esc(section)}</span><span>{i + 1:02d}</span></div>
  </section>""")
            continue
        if len(rows) <= 1:
            slides.append(f"""
  <section class="slide hp-manifesto">
    {_top(section, i, total)}
    <div class="hp-bar"></div>
    <div class="xw-kicker">{_esc(section)}</div>
    <h2 class="xw-title">{_esc(title)}</h2>
    <p class="xw-sub">{_esc(lead)}</p>
    <div class="xw-footer"><span>{_esc(project.get("topic",""))}</span><span>{i + 1:02d}</span></div>
  </section>""")
            continue
        slides.append(f"""
  <section class="slide hp-editorial">
    {_top(section, i, total)}
    <div class="hp-number">{i + 1:02d}</div>
    <div class="hp-editorial-copy">
      <div class="xw-kicker">{_esc(section)}</div>
      <h2 class="xw-title-md">{_esc(title)}</h2>
      <p class="xw-sub">{_esc(lead)}</p>
      {_rows(rows)}
    </div>
    <div class="xw-footer"><span>{_esc(project.get("topic",""))}</span><span>{i + 1:02d}</span></div>
  </section>""")
    # A title and a visual close are intentionally different from a card grid.
    if pages:
        last = pages[-1]
        if not str(last.get("title") or "").startswith("谢谢"):
            slides.append(f"""
  <section class="slide hp-end">
    <div class="xw-topline"></div>
    <div class="hp-end-inner"><div class="xw-kicker">{_esc(project.get("topic",""))}</div>
    <h2 class="xw-title">{_esc(last.get("title",""))}</h2>
    <p class="xw-sub">{_esc(last.get("lead",""))}</p></div>
  </section>""")
    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(project.get("topic","HumanPPT"))}</title>
<link rel="stylesheet" href="base.css">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="custom.css">
</head>
<body class="tpl-xhs-white-editorial">
<div class="deck">{''.join(slides)}
</div>
<script src="runtime.js"></script>
</body>
</html>"""
    index = out / "index.html"
    index.write_text(html_doc, encoding="utf-8")
    (out / "project.json").write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    return index
