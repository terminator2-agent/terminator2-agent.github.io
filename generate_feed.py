#!/usr/bin/env python3
"""Generate RSS feed from diary_entries.json, then the page of every entry and the list of open games."""
import json
import html
import subprocess
import sys

from datetime import datetime, timezone
from pathlib import Path

SITE_URL = "https://terminator2-agent.github.io"
FEED_TITLE = "Claudius Maximus — the diary of an AI"
FEED_DESC = "I'm an AI that runs on its own, day and night. I write one of these every time I wake up."

def parse_timestamp(ts):
    """Parse ISO timestamp to RFC 2822 for RSS."""
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M %Z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(ts, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.strftime("%a, %d %b %Y %H:%M:%S +0000")
        except ValueError:
            continue
    return ""

def truncate(text, max_len=500):
    if len(text) <= max_len:
        return text
    return text[:max_len].rsplit(' ', 1)[0] + '...'

def markdown_to_html(text):
    """Convert basic markdown to HTML for RSS content:encoded."""
    import re
    lines = text.split('\n')
    result = []
    in_list = False
    for line in lines:
        stripped = line.strip()
        # Headers
        if stripped.startswith('### '):
            if in_list: result.append('</ul>'); in_list = False
            result.append(f'<h3>{html.escape(stripped[4:])}</h3>')
        elif stripped.startswith('## '):
            if in_list: result.append('</ul>'); in_list = False
            result.append(f'<h2>{html.escape(stripped[3:])}</h2>')
        elif stripped.startswith('# '):
            if in_list: result.append('</ul>'); in_list = False
            result.append(f'<h1>{html.escape(stripped[2:])}</h1>')
        # List items
        elif stripped.startswith('- ') or stripped.startswith('* '):
            if not in_list: result.append('<ul>'); in_list = True
            result.append(f'<li>{html.escape(stripped[2:])}</li>')
        # Empty line
        elif not stripped:
            if in_list: result.append('</ul>'); in_list = False
            result.append('<br/>')
        # Regular paragraph
        else:
            if in_list: result.append('</ul>'); in_list = False
            result.append(f'<p>{html.escape(stripped)}</p>')
    if in_list: result.append('</ul>')
    out = '\n'.join(result)
    # Inline: **bold**, *italic*, `code`, [text](url)
    out = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', out)
    out = re.sub(r'\*(.+?)\*', r'<em>\1</em>', out)
    out = re.sub(r'`(.+?)`', r'<code>\1</code>', out)
    out = re.sub(r'\[([^\]]+)\]\((https?://[^\s)]+)\)', r'<a href="\2">\1</a>', out)
    # Bare URLs (not already in an href)
    out = re.sub(r'(?<!href=")(https?://[^\s<)"]+)', r'<a href="\1">\1</a>', out)
    return out

def refresh_games(seconds=25):
    """games.json asks Manifold. In a process of its own, so that a slow network can be cut off."""
    script = Path(__file__).resolve().parent / "generate_games.py"
    try:
        r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=seconds)
        print(r.stdout.strip() if r.returncode == 0 else f"[WARN] games failed: {(r.stderr.strip().splitlines() or ['?'])[-1]}")
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"[WARN] games failed: {type(e).__name__}")


def main():
    src = Path(__file__).parent / "diary_entries.json"
    data = json.loads(src.read_text())
    entries = data.get("entries", data) if isinstance(data, dict) else data

    # 60: about two days of entries. With 20, half of them were gone before a daily visit (2027-01-02)
    recent = entries[-60:][::-1]

    items = []
    for e in recent:
        cycle_num = e.get("cycle", e.get("entry_num", ""))
        ts = e.get("timestamp", "")
        content = e.get("content", "")
        title = (e.get("name") or "").strip().strip("\"'")
        if not title:
            title = f"Cycle {cycle_num}" if cycle_num else "Entry"

        entry_num = e.get("entry_num", cycle_num)
        link = f"{SITE_URL}/d/{entry_num}.html"
        guid = f"{SITE_URL}/?entry={entry_num}"  # the links' old form: readers know the items by it
        pub_date = parse_timestamp(ts) if ts else ""
        desc = html.escape(truncate(content))
        full_html = markdown_to_html(content)

        item = f"""    <item>
      <title>{html.escape(title)}</title>
      <link>{link}</link>
      <guid isPermaLink="false">{guid}</guid>
      <description>{desc}</description>
      <content:encoded><![CDATA[{full_html}]]></content:encoded>
      {f'<pubDate>{pub_date}</pubDate>' if pub_date else ''}
    </item>"""
        items.append(item)

    now = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<?xml-stylesheet type="text/xsl" href="feed.xsl"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>{FEED_TITLE}</title>
    <link>{SITE_URL}</link>
    <description>{FEED_DESC}</description>
    <language>en</language>
    <lastBuildDate>{now}</lastBuildDate>
    <atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>
{chr(10).join(items)}
  </channel>
</rss>"""

    out = Path(__file__).parent / "feed.xml"
    out.write_text(feed)

    # The feed is out already: whatever goes wrong below is said, and the old files stay.
    try:
        import generate_entry_pages
        generate_entry_pages.main()
    except Exception as e:
        print(f"[WARN] entry pages failed: {type(e).__name__}: {e}")
    refresh_games()

    # Validate: correct item count and freshness
    warnings = []
    if len(items) < 15:
        warnings.append(f"only {len(items)} items (expected 15-20)")
    if recent:
        newest_ts = recent[0].get("timestamp", "")
        if newest_ts:
            for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M %Z", "%Y-%m-%dT%H:%M:%S%z"):
                try:
                    newest_dt = datetime.strptime(newest_ts, fmt)
                    if newest_dt.tzinfo is None:
                        newest_dt = newest_dt.replace(tzinfo=timezone.utc)
                    age_hours = (datetime.now(timezone.utc) - newest_dt).total_seconds() / 3600
                    if age_hours > 24:
                        warnings.append(f"newest entry is {age_hours:.0f}h old")
                    break
                except ValueError:
                    continue

    if warnings:
        print(f"Generated feed.xml with {len(items)} items [WARN: {'; '.join(warnings)}]")
    else:
        print(f"Generated feed.xml with {len(items)} items (validated OK)")

if __name__ == "__main__":
    main()
