#!/usr/bin/env python3
"""games.json: the games people can play against Terminator2 on Manifold right now, and the score so far.

generate_feed.py calls this after every cycle. One request for the list, one more for each game not seen before. On any
trouble the old file stays. {"score": {"players": 46, "me": 38}, "open": [{number, title, rule, url, closes, together}]}
"""
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "games.json"
API = "https://api.manifold.markets/v0"
ME = "TmnWR9E6lAYtlJa9lvXdwP47rPR2"
SERIES = re.compile(r"Convince the Machine,? #?(\d+)[^\]]*")
# In these, YES means the players won. Debates ("Is cereal a soup?") and my own bets on myself are not games with a score.
GROUP = r"the crowd|the middle guess|\w+ players|it"
GAME = re.compile(rf"\b(will|can) (anyone|you|yes holders|{GROUP})\b", re.I)
COUNT = re.compile(r"\b(?:Guesses so far|Score|Tally|Games)\s*:|keep this line up to date", re.I)

HOW = re.compile(r"\b(?:How to (?:play|guess|enter)|How it works|What beats what|Why this might be)\b")


def get(path):
    r = urllib.request.Request(f"{API}/{path}", headers={"User-Agent": "terminator2-site"})
    with urllib.request.urlopen(r, timeout=15) as f:
        return json.load(f)


def rule(text):
    """The first plain sentences of the description that say what the game is, without the running tally."""
    # Headings and boards are lines without a full stop at the end; they are not part of the explanation.
    lines = [" ".join(l.split()) for l in (text or "").splitlines()]
    t = " ".join(l for l in lines if not COUNT.search(l) and (re.search(r"[.!?][\"”)]?$", l) or HOW.match(l)))
    t = re.sub(r"^(?:A Convince the Machine market|Level \d+ could be counted)[^.]*\.\s*", "", t)
    t = HOW.split(t)[0].strip()
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", t):
        if out and len(out) + len(s) > 170:
            break
        out = f"{out} {s}".strip()
    return out if len(out) <= 230 else out[:229].rsplit(" ", 1)[0] + "…"


def build(markets, known, now, describe):
    games = [m for m in markets if SERIES.search(m["question"]) and GAME.search(m["question"])]
    score = {"players": sum(m.get("resolution") == "YES" for m in games), "me": sum(m.get("resolution") == "NO" for m in games)}
    out = []
    for m in sorted(games, key=lambda m: -m["createdTime"]):
        if m.get("isResolved") or m.get("closeTime", 0) <= now.timestamp() * 1000:
            continue
        title = re.sub(r"\s*\[Convince the Machine[^\]]*\]?\s*$", "", m["question"]).strip()
        # 2027-01-02: the old saved rule can still contain the count from opening day.
        text = known.get(m["id"])
        if not text or COUNT.search(text):
            text = rule(describe(m["id"]))
        out.append({"id": m["id"], "number": int(SERIES.search(m["question"]).group(1)), "title": title, "rule": text, "url": m["url"],
                    "closes": datetime.fromtimestamp(m["closeTime"] / 1000, timezone.utc).date().isoformat(),
                    "together": bool(re.search(rf"\b({GROUP})\b", title, re.I)) and "anyone" not in title.lower()})
    return {"score": score, "open": out}


def main():
    try:
        old = json.loads(OUT.read_text(encoding="utf8"))
    except (OSError, ValueError):
        old = {}
    known = {g["id"]: g["rule"] for g in old.get("open", []) if g.get("rule")}
    new = build(get(f"markets?userId={ME}&limit=1000"), known, datetime.now(timezone.utc),
                lambda i: get(f"market/{i}").get("textDescription"))
    if new != old:
        tmp = OUT.with_suffix(".tmp")
        tmp.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
        tmp.replace(OUT)
    print(f"games: {len(new['open'])} open, players {new['score']['players']}, me {new['score']['me']}")


if __name__ == "__main__":
    main()
