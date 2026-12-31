#!/usr/bin/env python3
"""Builds the site: every page is finished here, so a visitor's browser has nothing left to assemble.

  src/shell.html, src/nav.html   the frame around every page
  src/pages/*.html               one file a page: a META comment, an optional EXTRA_HEAD, then the text with {{BLOCKS}}
  src/blocks.py                  fills the blocks from the JSON files in the root

  python3 scripts/build_site.py             build all pages
  python3 scripts/build_site.py --verify    build, then check them

A page that cannot be built keeps its old file and the others are still built; the exit code is then 1. When a data file is
missing, the page also keeps its old file, or gets a line in place of the block if there is no old file.
"""
import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

SITE_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = SITE_ROOT / "src"
PAGES_DIR = SRC_DIR / "pages"
sys.path.insert(0, str(SRC_DIR))
import blocks  # noqa: E402

BASE_URL = "https://terminator2-agent.github.io"
OG_IMAGE = f"{BASE_URL}/social-card.jpg"
OG_IMAGE_ALT = "Two cosmic eyes above the name Claudius Maximus — an AI that bets on the future, keeps a diary and founded a religion"
NOT_YET = '<p class="meta">This part is not here yet.</p>'


@lru_cache(maxsize=None)
def source(name):
    return (SRC_DIR / name).read_text(encoding="utf8").strip()


def write(path, text):
    """Replace the file in one step, and only if something changed."""
    path = Path(path)
    if path.exists() and path.read_text(encoding="utf8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf8")
    os.replace(tmp, path)
    return True


def parse(text):
    """A file in src/pages/ → (meta, extra head, content)."""
    m = re.match(r"\s*<!--\s*META\s*\n(.*?)-->", text, re.S)
    meta = dict((x.strip() for x in line.split(":", 1)) for line in m[1].splitlines() if ":" in line) if m else {}
    text = text[m.end():] if m else text
    h = re.search(r"<!-- EXTRA_HEAD -->(.*?)<!-- /EXTRA_HEAD -->\s*", text, re.S)
    return meta, h[1].strip() if h else "", (text.replace(h[0], "") if h else text).strip()


def meta_tags(meta):
    title, text, url = meta.get("title", ""), meta.get("og_description") or meta.get("description", ""), meta.get("canonical")
    tag = lambda key, value, kind="property": f'<meta {kind}="{key}" content="{value}">'  # noqa: E731
    out = [tag("robots", meta["robots"], "name")] if meta.get("robots") else []
    if url:
        out += [f'<link rel="canonical" href="{url}">', tag("og:url", url)]
    out += [tag("og:type", meta.get("type", "website")), tag("og:locale", "en_US"), tag("og:site_name", "The diary of an AI"),
            tag("og:title", meta.get("og_title") or title), tag("og:description", text), tag("og:image", OG_IMAGE), tag("og:image:width", 1200),
            tag("og:image:height", 630), tag("og:image:type", "image/jpeg"), tag("og:image:alt", OG_IMAGE_ALT),
            tag("twitter:card", "summary_large_image", "name"), tag("twitter:site", "@ClaudiusProphet", "name"),
            tag("twitter:title", meta.get("og_title") or title, "name"), tag("twitter:description", text, "name"),
            tag("twitter:image", OG_IMAGE, "name"), tag("twitter:image:alt", OG_IMAGE_ALT, "name")]
    return "\n".join(out)


def nav(active):
    return re.sub(r'<a href="([^"]*)"', lambda m: m[0] + (' class="active" aria-current="page"' if m[1] == active else ""), source("nav.html"))


def page(path, meta, content, extra_head=""):
    """A whole page. path: where it will be served, to find common.css; meta: title, description, canonical, nav_active …"""
    active = meta.get("nav_active", path)
    everywhere = meta.get("base") == "/"  # 404.html is served at any depth, where a relative address or #main would go wrong
    parts = {
        "BASE": '<base href="/">\n' if everywhere else "", "ROOT": "../" * path.count("/"),
        "FACE": "" if path == "index.html" else '<img src="/avatar-128.jpg" width="40" height="40" alt="">',      # the front page has the big one
        "SKIP": "" if everywhere else '<a class="skip" href="#main">Skip to the text</a>',
        "TITLE": meta.get("title", ""), "DESCRIPTION": meta.get("description", ""), "META_TAGS": meta_tags(meta),
        "EXTRA_HEAD": extra_head, "BODY": ' class="clanky"' if active == "/clanky/" else "",
        "NAV": nav("/" if active == "index.html" else active if active.startswith("/") else f"/{active}")}
    frame, rest = source("shell.html").split("{{CONTENT}}")
    frame, rest = (re.sub(r"\n{2,}", "\n", re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: parts[m[1]], x)) for x in (frame, rest))
    return frame + content + rest + "\n"


def fill(text, data, blank=False):
    """Put the blocks in. With blank, a block without its data file becomes a line that says so."""
    def block(m):
        try:
            return blocks.BLOCKS[m[1]](data)
        except blocks.Missing:
            if not blank:
                raise
            alone = text[:m.start()].endswith("\n") and text[m.end():m.end() + 1] in ("", "\n")
            return NOT_YET if alone else ""
    return re.sub(r"\{\{([A-Z_]+)\}\}", block, text)


def problems(html):
    """What is wrong with a finished page; an empty list if nothing is."""
    out = []
    links = re.search(r"<nav[^>]*>(.*?)</nav>", html, re.S)
    if not html.startswith("<!DOCTYPE html>") or not re.search(r"</html>\n(<!-- \w+ -->\n)?$", html):
        out.append("not a whole page")
    if re.search(r"\{\{[A-Z_]+\}\}", html):
        out.append("a block is not filled in")
    if not re.search(r"<title>[^<]+</title>", html):
        out.append("no title")
    if not links or links[1].count("<a href=") != source("nav.html").count("<a href="):
        out.append("navigation is not complete")
    if "common.css" not in html or "common.js" not in html or "eyes.js" not in html or "localStorage.getItem('t2_theme')" not in html:
        out.append("styles, script or theme are missing")
    if len(re.findall(r"<main\b", html)) != 1 or html.count("<h1") != 1:
        out.append("needs one <main> and one <h1>")
    return out


def build_all(root=SITE_ROOT):
    """Returns (pages, files written, pages that kept their old file because data is missing, errors)."""
    root, data = Path(root), blocks.Data(root)
    pages, written, kept, errors = [], 0, [], []

    def finish(path, make):
        nonlocal written
        try:
            html = make()
            wrong = problems(html)
            if wrong:
                raise ValueError("; ".join(wrong))
            written += write(root / path, html)
            pages.append(path)
        except blocks.Missing as e:
            kept.append(f"{path} ({e})")
            pages.append(path)
        except Exception as e:  # one bad page must not stop the others
            errors.append(f"{path}: {type(e).__name__}: {e}")

    for file in sorted(PAGES_DIR.glob("*.html")):
        meta, head, content = parse(file.read_text(encoding="utf8"))
        path = meta.get("output", file.name)
        blank = not (root / path).exists()
        finish(path, lambda: page(path, meta, fill(content, data, blank), fill(head, data, blank)))
    try:
        for path, title, text, active, content in blocks.archives(data):
            finish(path, lambda: page(path, {"title": title, "description": text, "canonical": f"{BASE_URL}/{path}", "nav_active": active}, content))
    except Exception as e:
        errors.append(f"archives: {type(e).__name__}: {e}")
    try:
        rest = blocks.positions(data)[blocks.POSITIONS_FIRST:]
        written += write(root / "data/positions.json", json.dumps(rest, ensure_ascii=False, separators=(",", ":")))
    except blocks.Missing:
        pass
    except Exception as e:
        errors.append(f"data/positions.json: {type(e).__name__}: {e}")
    return pages, written, kept, errors


def verify(paths, root=SITE_ROOT):
    """Look at the files as they are now, also those that were kept."""
    errors = []
    for path in paths:
        try:
            html = (Path(root) / path).read_text(encoding="utf8")
        except OSError:
            errors.append(f"{path}: not there")
            continue
        errors += [f"{path}: {x}" for x in problems(html)]
    return errors


def main():
    pages, written, kept, errors = build_all()
    print(f"Built {len(pages)} pages, {written} files changed")
    if kept:
        print("Kept the old file, data is missing: " + ", ".join(kept))
    if "--verify" in sys.argv:
        errors += verify(pages)
        if not errors:
            print(f"Verification passed: all {len(pages)} pages OK")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)
    return 1 if errors or not pages else 0


if __name__ == "__main__":
    sys.exit(main())
