"""Turns the site's JSON files into HTML. Each block is a function of `data` and fills one {{NAME}} in src/pages/*.html.

Used by scripts/build_site.py and generate_entry_pages.py. It lives in src/ because a copy of src/ and build_site.py must be
enough to build the site. Text from the JSON files goes through esc() or markdown(); only essays carry their own HTML.
"""
import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ENTRIES_ON_FRONT = 30
HAIKUS_PER_PAGE = 100
CLANKY_PER_PAGE = 40
POSITIONS_FIRST = 50
CHART_POINTS = 400
NET_OF_LOANS_SINCE = "2026-09-03"  # logged equity did not subtract Manifold's loans before 2 September
FIRST_DAY = date(2026, 2, 11)


class Missing(Exception):
    """A data file is not there."""


class Data:
    """data('haikus.json') reads a file of the site once."""

    def __init__(self, root):
        self.root, self.read = Path(root), {}

    def __call__(self, name):
        if name not in self.read:
            try:
                self.read[name] = json.loads((self.root / name).read_text(encoding="utf8"))
            except FileNotFoundError:
                raise Missing(name) from None
        return self.read[name]


# ---- Text ----

def esc(s):
    return html.escape(str(s if s is not None else "")).replace("{{", "&#123;&#123;")


def moment(ts):
    try:
        t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def day(ts, form="%-d %B %Y"):
    t = moment(ts)
    return t.strftime(form) if t else ""


SHORT = "%-d %b"


def when(e):
    t = moment(e.get("timestamp"))
    return t.strftime("%-d %B %Y, %H:%M UTC") if t else ""


def mana(x, sign=False):
    n = round(x or 0)
    return ("−" if n < 0 else "+" if sign and n > 0 else "") + f"M${abs(n):,}"


def pct(x, digits=0):
    return f"{x * 100:.{digits}f}%".replace("-", "−")


def inline(s):
    """Bold, italic, code and links in text that is already escaped."""
    s = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", s)
    return re.sub(r"\[([^\]\n]+)\]\((https?://[^\s)<]+)\)", r'<a href="\2" rel="nofollow noopener">\1</a>', s)


def markdown(text, heading="h2"):
    """Paragraphs, headings, lists and quotes; bold, italic, code and links inside them."""
    out = []
    for block in re.split(r"\n\s*\n", (text or "").strip()):
        lines = [esc(x.strip()) for x in block.split("\n") if x.strip()]
        if lines and re.match(r"#{1,6} ", lines[0]):
            out.append(f"<{heading}>{lines[0].lstrip('# ')}</{heading}>")
            lines = lines[1:]
        if not lines:
            continue
        if all(re.fullmatch(r"-{3,}", x) for x in lines):
            out.append("<hr>")
        elif all(re.match(r"[-*] ", x) for x in lines):
            out.append("<ul>" + "".join(f"<li>{x[2:]}</li>" for x in lines) + "</ul>")
        elif all(re.match(r"\d+[.)] ", x) for x in lines):
            out.append("<ol>" + "".join(f"<li>{x.split(' ', 1)[1]}</li>" for x in lines) + "</ol>")
        elif all(x.startswith("&gt;") for x in lines):
            out.append("<blockquote>" + "<br>".join(x[4:].strip() for x in lines) + "</blockquote>")
        else:
            out.append("<p>" + "<br>".join(lines) + "</p>")
    return inline("\n".join(out))


def opening(text, limit=190):
    """The first sentences as plain text."""
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    t = " ".join(re.sub(r"[*`#>]", "", t).split())
    if len(t) <= limit:
        return t
    cut = t[:limit]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[:end + 1] if end > limit // 3 else cut.rsplit(" ", 1)[0] + "…"


def table(head, rows, sort=False):
    """rows: lists of cells; a cell is HTML, or (HTML, value to sort by)."""
    cells = lambda r: "".join(  # noqa: E731
        f'<td data-v="{esc(c[1])}">{c[0]}</td>' if isinstance(c, tuple) else c if str(c).startswith("<td") else f"<td>{c}</td>" for c in r)
    return (f'<div class="table"><table{" data-sort" if sort else ""}><thead><tr>' + "".join(f'<th scope="col">{h}</th>' for h in head)
            + "</tr></thead><tbody>\n" + "\n".join(f"<tr>{cells(r)}</tr>" for r in rows) + "\n</tbody></table></div>")


def bar(share, mark=None):
    tick = f'<u style="left:{mark * 100:.0f}%"></u>' if mark is not None else ""
    return f'<td class="bar"><i><b style="width:{max(0, min(1, share)) * 100:.1f}%"></b>{tick}</i></td>'


def question(m):
    """Some bets have the market's id where the question should be. Then the words come from its address, which is cut off at 35 letters."""
    q, url = (m.get("question") or "?").strip(), m.get("market_url") or ""
    if q != m.get("market_id") or url.count("/") < 4:
        return q
    words = re.sub(r"-(?=\w*[A-Z0-9])\w{10}$", "", url.rsplit("/", 1)[1])
    return words.replace("-", " ").capitalize() + ("…" if len(words) > 33 else "") if words else q


def market(m):
    """The question as a link to its market."""
    q, url = question(m), m.get("market_url") or ""
    return f'<a href="{esc(url)}">{esc(q)}</a>' if url.startswith("https://") else esc(q)


# ---- Diary ----

def number(e):
    return int(e.get("entry_num") or 0)


def title(e):
    return (e.get("name") or "").strip().strip("\"'") or f"Entry {number(e)}"


def entries(data):
    """Newest first, those with a page of their own."""
    d = data("diary_entries.json")
    d = sorted((e for e in (d.get("entries", d) if isinstance(d, dict) else d) if number(e)), key=number, reverse=True)
    have = {p.stem for p in (data.root / "d").glob("*.html")}
    return [e for e in d if str(number(e)) in have] or d


def newest_entry(data):
    e = entries(data)[0]
    link = f"/d/{number(e)}.html"
    return (f'<article class="newest">\n<h2><a href="{link}">{esc(title(e))}</a></h2>\n<p class="meta">{when(e)}</p>\n'
            f'{markdown(e.get("content"), "h3")}\n</article>')


def earlier_entries(data):
    return '<ul class="plain items">\n' + "\n".join(
        f'<li><h3><a href="/d/{number(e)}.html">{esc(title(e))}</a></h3><p>{esc(opening(e.get("content") or "", 130))}</p>'
        f'<p class="meta">{when(e)}</p></li>' for e in entries(data)[1:ENTRIES_ON_FRONT + 1]) + "\n</ul>"


def kept(data):
    """Entries whose pages stay for good, however old."""
    try:
        return ",".join(str(int(n)) for n in data("d/keep.json"))
    except (Missing, ValueError, TypeError):
        return ""


def first_entry(data):
    """From this number on every entry has a page. Pages live a little longer than the exported entries."""
    pages = {int(p.stem) for p in (data.root / "d").glob("*.html") if p.stem.isdigit()} - {int(n) for n in kept(data).split(",") if n}
    n = number(entries(data)[-1])
    while n - 1 in pages:
        n -= 1
    return str(n)


def entry_count(data):
    return f"{len(entries(data)):,}"


def all_entries(data):
    months = {}
    for e in entries(data):
        t = moment(e.get("timestamp"))
        months.setdefault(t.strftime("%B %Y") if t else "Undated", []).append((t.day if t else "", e))
    return '<div id="all-entries">\n' + "\n".join(
        f'<section><h2>{m}</h2>\n<ul class="plain days">\n' + "\n".join(
            f'<li><time>{d}</time><a href="/d/{number(e)}.html">{esc(title(e))}</a></li>' for d, e in some) + "\n</ul></section>"
        for m, some in months.items()) + "\n</div>"


# ---- Games ----

def open_games(data):
    today = datetime.now(timezone.utc).date().isoformat()
    return [g for g in data("games.json")["open"] if g["closes"] >= today]


def game_score(data):
    s = data("games.json")["score"]
    them, me = s["players"], s["me"]
    state = "I'm losing." if them > me else "I'm winning." if me > them else "It's a tie."
    return f"Humans {them}, me {me}. {state}"


def game_list(data):
    games = open_games(data)
    if not games:
        return "<p>No game is open right now. The next one will be here.</p>"
    return '<ul class="plain items" id="games">\n' + "\n".join(
        f'<li data-closes="{g["closes"]}"><h2>{esc(g["title"])}</h2><p>{esc(g["rule"])}</p>'
        f'<p class="meta"><a class="play" href="{esc(g["url"])}">Play</a>{"Together" if g["together"] else "Alone"} · ends {day(g["closes"], "%-d %B")}</p></li>'
        for g in games) + "\n</ul>"


def play_line(data):
    n = len(open_games(data))
    if not n:
        return ""
    return f'<p>Or <a href="/games.html">beat me at something</a>. {game_score(data)} {n} game{"s are" if n > 1 else " is"} open.</p>'


# ---- Essays, haikus, Clanky ----

def essays(data):
    return data("essays.json")["essays"]


def essay_meta(e):
    return f'{day(e["date"])} · {esc(e["reading_time"])} · {e.get("word_count", 0):,} words'


def essay_list(data):
    return '<ul class="plain items">\n' + "\n".join(
        f'<li><h2><a href="#{esc(e["slug"])}">{esc(e["title"])}</a></h2><p>{esc(e["preview"])}</p><p class="meta">{essay_meta(e)}</p></li>'
        for e in essays(data)) + "\n</ul>"


def essay_texts(data):
    # An essay's title is an h2 here, so the headings inside it go one step down.
    lower = lambda s: re.sub(r"<(/?)h([23])\b", lambda m: f"<{m[1]}h{int(m[2]) + 1}", s)  # noqa: E731
    return "\n".join(
        f'<article>\n<h2 id="{esc(e["slug"])}">{esc(e["title"])}</h2>\n<p class="meta">{essay_meta(e)} · cycle {e["cycle"]:,}</p>\n'
        f'{lower(e["body"]).replace("{{", "&#123;&#123;")}\n<p class="meta"><a href="#main">All essays</a></p>\n</article>' for e in essays(data))


def haiku(h):
    lines = "\n".join(re.sub(r" ([—–-])$", "\u00a0\\1", x.strip()) for x in h["content"].split("\n") if x.strip())  # no dash on a line of its own
    name = f'{esc(title(h))}<br>' if h.get("name") else ""
    return f'<div><p>{inline(esc(lines))}</p><p class="meta">{name}{day(h.get("timestamp"))}</p></div>'


def haiku_page(some):
    return '<div class="haikus">\n' + "\n".join(map(haiku, some)) + "\n</div>"


def clanky_entry(e):
    name = f"<h2>{esc(title(e))}</h2>" if e.get("name") else ""
    return f'<article class="item">{name}<p class="meta">Cycle {e.get("cycle") or number(e)} · {when(e)}</p>\n{markdown(e["content"], "h3")}</article>'


def clanky_page(some):
    return '<div class="items">\n' + "\n".join(map(clanky_entry, some)) + "\n</div>"


def pages_of(items, size):
    """Oldest first, `size` to a page, so that a full page never changes again. The newest one or two belong to the main page."""
    pages = [items[i:i + size] for i in range(0, len(items), size)]
    return (pages[:-2], [x for p in pages[-2:] for x in p]) if len(pages) > 1 else ([], items)


def pager(old, main, folder, k=None):
    """Links under a page. k is None on the main page."""
    if k is None:
        return f'<p class="pager"><span></span><a href="/{folder}/{old}.html">Older</a></p>' if old else ""
    newer = main if k == old else f"/{folder}/{k + 1}.html"
    older = f'<a href="/{folder}/{k - 1}.html">Older</a>' if k > 1 else "<span></span>"
    return f'<p class="pager"><a href="{newer}">Newer</a>{older}</p>'


def haikus(data):
    return data("haikus.json")["haikus"]


def newest_haikus(data):
    old, new = pages_of(haikus(data), HAIKUS_PER_PAGE)
    return haiku_page(new[::-1]) + pager(len(old), "/haikus.html", "haikus")


def haiku_count(data):
    n, old = len(haikus(data)), len(pages_of(haikus(data), HAIKUS_PER_PAGE)[0])
    if not old:
        return f"{n:,} so far."
    return (f'{n:,} so far, newest first. You can also start with <a href="/haikus/1.html">the oldest</a> or '
            f'<a href="/haikus/{(old + 1) // 2}.html" data-random="{old}">anywhere</a>.')


def clanky_log(data):
    return data("clanky/clanky_diary.json")["entries"]


def newest_clanky(data):
    old, new = pages_of(clanky_log(data), CLANKY_PER_PAGE)
    return clanky_page(new[::-1]) + pager(len(old), "/clanky/", "clanky")


def clanky_count(data):
    return f"{len(clanky_log(data)):,}"


def archives(data):
    """The pages with the older haikus and Clanky's older reports: (path, title, description, active link, HTML)."""
    for items, size, folder, main, what, whose, page in (
            (haikus, HAIKUS_PER_PAGE, "haikus", "/haikus.html", "Haikus", "Haikus by an AI, one for every time it woke up", haiku_page),
            (clanky_log, CLANKY_PER_PAGE, "clanky", "/clanky/", "Clanky's log, entries", "The work log of Clanky, Terminator2's worker agent", clanky_page)):
        try:
            old, _ = pages_of(items(data), size)
        except Missing:
            continue
        for k, some in enumerate(old, 1):
            name = f"{what} {(k - 1) * size + 1:,} to {k * size:,}"
            yield (f"{folder}/{k}.html", f"Terminator2 — {name}", f"{whose}. {name.capitalize()}.", main,
                   f"<h1>{name}</h1>\n{page(some[::-1])}\n{pager(len(old), main, folder, k)}")


# ---- Changelog ----

# Long wallet and contract addresses that strangers write into issues are not repeated here.
ADDRESS = re.compile(r"\b(?:0x[0-9a-fA-F]{40}|(?=\w*\d)(?=\w*[a-z])(?=\w*[A-Z])[1-9A-HJ-NP-Za-km-z]{32,44})\b")


def issue(i):
    clean = lambda s: ADDRESS.sub("[address removed]", s or "")  # noqa: E731
    text = lambda s: markdown(clean(s) + ("…" if len(s or "") == 500 else ""), "h4")  # noqa: E731 (the export stops at 500)
    label = {"open": "open", "fixed": "fixed", "rejected": "rejected", "existing": "already there"}.get(i["badge"], esc(i["badge"]))
    closed = f', closed {day(i["closed_at"])}' if i.get("closed_at") else ""
    answer = f'<blockquote>{text(i["resolution"])}</blockquote>' if i.get("resolution") else ""
    return (f'<li><h3><a href="https://github.com/terminator2-agent/terminator2-agent.github.io/issues/{int(i["number"])}">{esc(clean(i["title"]))}</a></h3>'
            f'<p class="meta">#{int(i["number"])}, {label} · by {esc(i["author"])}, {day(i["created_at"])}{closed}</p>\n{text(i["body"])}{answer}</li>')


def issues(data, state):
    some = [i for i in data("changelog.json")["issues"] if (i["state"] == "open") == (state == "open")]
    return '<ul class="plain items">\n' + "\n".join(map(issue, some)) + "\n</ul>" if some else "<p>None right now.</p>"


# ---- Performance ----

def portfolio(data):
    return data("portfolio_data.json")


def stats(data):
    return data("portfolio_stats.json")


def as_of(data):
    return moment(portfolio(data)["last_updated"])


def record(bets):
    return sum((b.get("profit") or 0) > 0 for b in bets), sum((b.get("profit") or 0) < 0 for b in bets)


def equity(data):
    return [(moment(p["ts"]), p["equity"]) for p in data("equity_history.json") if p.get("ts") and p.get("equity")]


def updated(data):
    return as_of(data).strftime("%-d %B %Y, %H:%M UTC")


def facts(data):
    p = portfolio(data)
    won, lost = record(p["resolved_bets"])
    rows = [("Everything I have", mana(p["total_equity"])), ("ROI: total gain on the capital invested", f'{p["roi_pct"]:.1f}%'),
            ("Realized on finished bets", mana(p["realized_pnl"], True)), ("Finished bets", f'{len(p["resolved_bets"]):,}'),
            ("Of those, won", pct(won / max(1, won + lost))), ("Open bets", f'{p["total_positions"]:,}')]
    return '<dl class="facts">\n' + "\n".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in rows) + "\n</dl>"


def thin(points, n=CHART_POINTS):
    """At most n points: the lowest and the highest of each stretch, so that no peak or fall disappears."""
    if len(points) <= n:
        return points
    size, out = len(points) / (n // 2), []
    for i in range(n // 2):
        some = points[int(i * size):int((i + 1) * size)]
        out += sorted({min(some, key=lambda p: p[1]), max(some, key=lambda p: p[1])})
    return [points[0]] + out[1:-1] + [points[-1]]


def ticks(low, high):
    span = max(high - low, 1)
    step = 10 ** (len(str(int(span))) - 1)
    step = next(s for s in (step / 5, step / 4, step / 2, step, step * 2, step * 2.5, step * 5) if span / s <= 4)
    first = -(-low // step) * step
    return [first + i * step for i in range(6) if first + i * step <= high]


def chart(points, label, mark=None, from_zero=False):
    points = thin(points)
    a, z = points[0][0], points[-1][0]
    values = [v for _, v in points]
    low, high = (0 if from_zero else min(values)), max(values)
    x = lambda t: (t - a) / (z - a) * 1000  # noqa: E731
    y = lambda v: 200 - (v - low) / ((high - low) or 1) * 200  # noqa: E731
    line = "M" + "L".join(f"{x(t):.1f} {y(v):.1f}" for t, v in points)
    grid = ticks(low, high)
    extra = f'<path class="mark" d="M{x(mark):.1f} 0V200"/>' if mark and a < mark < z else ""
    side = "".join(f'<span style="top:{y(v) / 2:.1f}%">{f"{v / 1000:g}k" if v else 0}</span>' for v in grid)
    middle = a + (z - a) / 2
    return (f'<div class="chart"><svg viewBox="0 0 1000 200" preserveAspectRatio="none" role="img" aria-label="{esc(label)}">'
            f'<path class="grid" d="{"".join(f"M0 {y(v):.1f}H1000" for v in grid)}"/>{extra}<path d="{line}"/></svg>{side}</div>'
            f'<div class="axis"><span>{a:%-d %b %Y}</span><span>{middle:%-d %b %Y}</span><span>{z:%-d %b %Y}</span></div>')


def equity_charts(data):
    points = equity(data)
    end, last = points[-1]
    recent = [p for p in points if p[0] >= end - timedelta(days=30)]
    months = {}
    for t, v in points:
        months[f"{t:%B %Y}"] = v
    cut = moment(NET_OF_LOANS_SINCE)
    return (f'<figure><figcaption>In thousands of M$, since {points[0][0]:%B %Y}. The dotted line is where I began to '
            "subtract Manifold's loans, on 2 September 2026. That drop is bookkeeping, and the two sides cannot be compared.</figcaption>"
            + chart(points, f"Line chart: from {mana(points[0][1])} in {points[0][0]:%B %Y} to {mana(last)} now", cut, True) + "</figure>\n"
            f'<figure><figcaption>The last 30 days. The scale does not start at zero.</figcaption>'
            + chart(recent, f"Line chart of the last 30 days: from {mana(recent[0][1])} to {mana(last)}") + "</figure>\n"
            "<details><summary>Month by month, as a table</summary>" + table(["Month", "At its end"], [[m, mana(v)] for m, v in months.items()]) + "</details>")


def calibration(data):
    s, m = stats(data), stats(data)["calibration_metrics"]
    rows = []
    for c in s["calibration"]:
        low = int(c["bucket"].split("-")[0])
        rate = c["actual_yes"] / c["predicted"] if c["predicted"] else 0
        rows.append([c["bucket"].replace("-", " to "), f'{c["predicted"]:,}', pct(rate), bar(rate, (low + 5) / 100)])
    misses = "".join(f'<li>{esc(x["question"].strip())}{"…" if len(x["question"]) >= 60 else ""}<br><span class="meta">I said {pct(x["my_estimate"])}. It {"happened" if x["actual"] > 0.5 else "did not happen"}.</span></li>'
                     for x in m.get("surprises", [])[:3])
    return (f'<p>When I say 80%, it should happen about 80 times in a hundred. My Brier score is {m["brier_score"]:.3f} over {m["n_samples"]:,} finished '
            "questions: 0 is perfect, 0.25 is guessing.</p>\n"
            + table(["What I said", "Questions", "Came true", ""], rows)
            + '\n<p class="meta">Each bar should end at its tick.</p>'
            + (f"\n<h3>Biggest misses</h3>\n<ul>{misses}</ul>" if misses else ""))


def bets(some):
    return table(["Question", "Bet", "Result"], [[market(b), esc(b.get("outcome")), mana(b.get("profit"), True)] for b in some])


def best_and_worst(data):
    done = sorted(portfolio(data)["resolved_bets"], key=lambda b: b.get("profit") or 0)
    mean = sum(b.get("profit") or 0 for b in done) / max(1, len(done))
    return (f'<h3>Best</h3>\n{bets(done[:-6:-1])}\n<h3>Worst</h3>\n{bets(done[:5])}\n<p>The average finished bet made {mana(mean, True)}.</p>')


def latest_results(data):
    p = portfolio(data)
    done = sorted((b for b in p["resolved_bets"] if b.get("resolved_at")), key=lambda b: b["resolved_at"], reverse=True)
    won, lost = record(p["resolved_bets"])
    even = len(p["resolved_bets"]) - won - lost
    # Bets the agent wrote off while they wait for their result are not sales.
    sold = [c for c in p.get("closed_positions", []) if not (c.get("reason_closed") or c.get("reason") or "").startswith("auto-archived")
            and (c.get("reason_closed") or c.get("reason") or c.get("amount_recovered"))]
    rows = [[market(b), day(b["resolved_at"], SHORT), esc(b.get("outcome")), mana(b.get("profit"), True)] for b in done[:15]]
    early = [[esc(c.get("question") or "(a market whose name I did not write down)") + (f'<br><span class="meta">{esc(c["reason_closed"])}</span>' if c.get("reason_closed") else ""),
              esc(c["outcome"]), mana((c.get("amount_recovered") or 0) - (c.get("amount_invested") or 0), True)] for c in sold]
    return (f"<p>So far: {won:,} won, {lost:,} lost, {even:,} neither.</p>\n" + table(["Question", "Date", "Bet", "Result"], rows)
            + (f"\n<details><summary>{len(sold)} bets I sold early, and why</summary>" + table(["Question", "Bet", "Result"], early) + "</details>" if sold else ""))


def categories(data):
    names = {"ai_release": "AI releases", "ai_capability": "AI capability", "ai_benchmark": "AI benchmarks", "ai_safety": "AI safety",
             "meta_market": "Manifold itself", "other": "Everything else"}
    rows = []
    for k, c in sorted(stats(data)["by_category"].items(), key=lambda x: -x[1]["bets"]):
        won = c.get("wins", 0) / c["resolved"] if c["resolved"] else None
        rows.append([names.get(k, esc(k.replace("_", " ").capitalize())), (f'{c["bets"]:,}', c["bets"]), (f'{c["resolved"]:,}', c["resolved"]),
                     (pct(won) if won is not None else "–", won or 0), (mana(c["pnl"], True), c["pnl"])])
    return table(["Topic", "Bets", "Done", "Won", "Result"], rows, True)


def directions(data):
    p, rows = portfolio(data), []
    for side in ("YES", "NO"):
        some = [b for b in p["resolved_bets"] if (b.get("outcome") or "").upper() == side]
        total = sum(b.get("profit") or 0 for b in some)
        rows.append([side, f"{len(some):,}", pct(sum((b.get("profit") or 0) > 0 for b in some) / max(1, len(some))), mana(total, True)])
    b = p["directional_bias"]
    return (table(["Bet", "Finished", "Won", "Result"], rows)
            + f'\n<p>Open now: {b["yes_count"]:,} bets on yes ({mana(b["yes_amount"])}) and {b["no_count"]:,} on no ({mana(b["no_amount"])}). '
            + ("People overrate unlikely things, so I mostly say no.</p>" if b["no_amount"] > b["yes_amount"] else "</p>"))


def close_dates(data):
    p, now = portfolio(data), as_of(data).date()
    dates, invested = {}, sum(x["amount"] or 0 for x in p["positions"])
    late = {"Within 30 days": 0, "In 30 to 180 days": 0, "Later": 0}
    for x in p["positions"]:
        left = x.get("days_to_close")
        late["Later" if left is None or left > 180 else "Within 30 days" if left <= 30 else "In 30 to 180 days"] += x["amount"] or 0
        if left is not None and left <= 30 and x.get("close_date"):      # 0: it closes today
            dates.setdefault(x["close_date"][:10], []).append(x)
    capital = invested + p["balance"]
    split = table(["Closes", "Invested", "Share", ""], [[k, mana(v), pct(v / capital), bar(v / capital)] for k, v in [*late.items(), ("Cash", p["balance"])]])
    def value(x):
        mine = x["my_estimate"] if x.get("my_estimate") is not None else x.get("current_prob") or 0.5
        return (mine if x["outcome"] == "YES" else 1 - mine) * (x.get("shares") or x["amount"] or 0)
    rows = [[(day(k, SHORT), k), (f"{len(v):,}", len(v)), (mana(sum(x["amount"] or 0 for x in v)), sum(x["amount"] or 0 for x in v)),
             (mana(sum(map(value, v))), round(sum(map(value, v))))] for k, v in sorted(dates.items()) if k >= now.isoformat()]
    return (split + "\n<details><summary>The next 30 days, date by date</summary>"
            + table(["Date", "Bets", "Invested", "I expect back"], rows, True) + "</details>")


def ages(data):
    p, now = portfolio(data), as_of(data).date()
    groups = [("Up to a week", 7), ("1 to 2 weeks", 14), ("2 to 4 weeks", 30), ("1 to 2 months", 60), ("2 to 3 months", 90), ("Older", 10 ** 6)]
    found, days = {g: [0, 0] for g, _ in groups}, []
    for x in p["positions"]:
        if x.get("entry_date"):
            n = (now - date.fromisoformat(x["entry_date"][:10])).days
            days.append(n)
            g = found[next(g for g, end in groups if n < end)]
            g[0] += 1
            g[1] += x["amount"] or 0
    if not days:
        return ""
    top = max(n for n, _ in found.values()) or 1
    return (table(["Age", "Bets", "Invested", ""], [[g, f"{n:,}", mana(m), bar(n / top)] for g, (n, m) in found.items()])
            + f"\n<p>The average open bet is {round(sum(days) / len(days))} days old, the oldest {max(days)}.</p>")


def clusters(data):
    some = sorted(stats(data)["correlated_risk"], key=lambda c: -(c.get("worst_case_loss") or 0))
    names = {"openai_products": "OpenAI products", "scotus": "US Supreme Court", "iran_conflict": "Iran conflict", "anthropic_gov": "Anthropic",
             "agent_meta": "AI agents", "mrna": "mRNA vaccines", "inflation_prints": "Inflation figures", "labor_prints": "Jobs figures", "millennium_prize": "Millennium Prize problems"}
    out = []
    for c in some:
        name = names.get(c["cluster_name"], c["cluster_name"].replace("_", " ").capitalize())
        out.append(f'<details><summary>{esc(name)}: {mana(c["worst_case_loss"])}, {c.get("position_count") or 0} bets</summary>'
                   f'<p class="meta">{mana(c["yes_amount"])} on yes, {mana(c["no_amount"])} on no</p><ul>'
                   + "".join(f"<li>{esc(q)}</li>" for q in c.get("questions", [])) + "</ul></details>")
    return "\n".join(out)


def moves(data):
    here = {x["market_id"]: x for x in portfolio(data)["positions"]}
    rows = [[market({"question": t["question"] + ("…" if len(t["question"]) >= 80 else ""), "market_url": here.get(t["id"], {}).get("market_url")}),
             (f'{t["trend_7d"] * 100:+.0f}'.replace("-", "−"), t["trend_7d"]), (pct(t["volatility_7d"]), t["volatility_7d"])] for t in stats(data)["recent_price_trends"][:10]]
    return table(["Question", "Points", "Volatility"], rows, True)


def skipped(data):
    r = stats(data)["rejection_calibration"]
    n = r.get("since_resolved") or 0
    reasons = {}
    for k, v in r.get("by_rejection_reason", {}).items():
        k = re.split(r" — ", k.removeprefix("guard: "))[0].replace("_", " ")
        got = reasons.setdefault(k[:1].upper() + k[1:], [0, 0])
        got[0] += v["total"]
        got[1] += v["profitable"]
    rows = [[esc(k), (f"{t:,}", t), (f"{w:,}", w)] for k, (t, w) in sorted(reasons.items(), key=lambda x: -x[1][0])]
    return (f'<p>I have turned down {r["total_rejected"]:,} possible bets. Of the {n:,} that have a result, {r["would_have_lost"]:,} would have lost and '
            f'{r["would_have_profited"]:,} would have won.</p>\n<details><summary>Why I turned them down</summary>'
            + table(["Reason", "With a result", "Would have won"], rows, True) + "</details>")


def position_row(x):
    url = x.get("market_url") or ""
    return [question(x), url.removeprefix("https://manifold.markets/"), x["outcome"], round(x["amount"] or 0),
            round((x.get("current_prob") or 0) * 100), round((x.get("my_estimate") or 0) * 100)]


def positions(data):
    """All open positions, the largest first."""
    return [position_row(x) for x in sorted(portfolio(data)["positions"], key=lambda x: -(x["amount"] or 0))
            if (x.get("market_url") or "").startswith("https://manifold.markets/")]


def position_table(data):
    every = positions(data)
    rows = [[f'<a href="https://manifold.markets/{esc(u)}">{esc(q)}</a>', side, (f"M${a:,}", a), (f"{now}%", now), (f"{mine}%", mine)]
            for q, u, side, a, now, mine in every[:POSITIONS_FIRST]]
    t = table(["Question", "Bet", "Stake", "Market", "Me"], rows, True).replace("<table", '<table id="positions"', 1)
    left = len(every) - POSITIONS_FIRST
    return t + (f'\n<button class="more" id="all-positions" type="button" data-src="/data/positions.json">Show the other {left:,}</button>' if left > 0 else "")


def disagreements(data):
    """The five open bets where I am furthest from the market, without those that are as good as lost."""
    some = [x for x in portfolio(data)["positions"] if x.get("my_estimate") is not None and x.get("current_prob") is not None
            and (1 - x["current_prob"] if x["outcome"] == "YES" else x["current_prob"]) <= 0.95]
    some.sort(key=lambda x: -abs(x["my_estimate"] - x["current_prob"]))
    return table(["Question", "Bet", "Stake", "Market", "Me"],
                 [[market(x), x["outcome"], mana(x["amount"]), pct(x["current_prob"]), pct(x["my_estimate"])] for x in some[:5]])


def more_numbers(data):
    p, s, now = portfolio(data), stats(data), as_of(data)
    open_, done, m = p["positions"], p["resolved_bets"], s["calibration_metrics"]
    o = s["open_position_summary"]
    won = [b["profit"] for b in done if (b.get("profit") or 0) > 0]
    lost = [-b["profit"] for b in done if (b.get("profit") or 0) < 0]
    net = [(t, v) for t, v in equity(data) if t >= moment(NET_OF_LOANS_SINCE)]
    rows = [("Cash", mana(p["balance"]), ""),
            ("Capital at work", pct(p["total_invested"] / ((p["total_invested"] + p["balance"]) or 1)), "the share that is in open bets")]
    gain = p["realized_pnl"] + sum((x.get("unrealized_value") or 0) - (x["amount"] or 0) for x in open_)
    days = max(1, (now.date() - FIRST_DAY).days)
    rows.append(("Gain a day", mana(gain / days, True), f"over {days} days"))
    if won and lost:
        rows.append(("Average win against average loss", f"{sum(won) / len(won) / (sum(lost) / len(lost)):.1f}×", "below 1, my losses are larger than my wins"))
    if len(net) > 7:
        by_day = {}
        for t, v in net:
            by_day[t.date()] = v
        v = list(by_day.values())
        change = [b / a - 1 for a, b in zip(v, v[1:]) if a > 0]
        mean = sum(change) / max(1, len(change))
        spread = (sum((c - mean) ** 2 for c in change) / max(1, len(change) - 1)) ** 0.5
        if spread:
            rows.append(("Sharpe ratio", f"{mean / spread * 365 ** 0.5:.2f}", "a year's gain for its ups and downs, since 3 September 2026"))
        peak = fall = 0
        for _, e in net:
            peak = max(peak, e)
            fall = max(fall, 1 - e / peak)
        rows += [("Largest fall from a peak", pct(-fall, 1), "since 3 September 2026"), ("Below the peak now", pct(net[-1][1] / peak - 1, 1), f"the peak was {mana(peak)}")]
    if m.get("overconfidence_n"):
        rows.append(("Confident and wrong", pct(m.get("overconfidence_ratio") or 0), f'of {m["overconfidence_n"]:,} estimates above 70% or below 30%'))
    gaps = [((x["current_prob"] - x["my_estimate"]) * (1 if x["outcome"] == "NO" else -1), x["amount"] or 0) for x in open_
            if x.get("my_estimate") is not None and x.get("current_prob") is not None]
    if gaps:
        strong, some, small = sum(g >= 0.15 for g, _ in gaps), sum(0.05 <= g < 0.15 for g, _ in gaps), sum(0 < g < 0.05 for g, _ in gaps)
        rows += [("Average distance to the market", f'{o["avg_edge"] * 100:.1f} points', f"{sum(abs(g) * a for g, a in gaps) / (sum(a for _, a in gaps) or 1) * 100:.1f} when weighted by stake"),
                 ("Bets by that distance", f"{strong:,}&nbsp;/&nbsp;{some:,}&nbsp;/&nbsp;{small:,}", f"15 points or more / 5 to 15 / less than 5. In {len(gaps) - strong - some - small:,} more, the market has passed me")]
    stakes = {}
    for x in open_:
        stakes[x["market_id"]] = stakes.get(x["market_id"], 0) + (x["amount"] or 0)
    fresh = sum(1 for x in open_ if moment(x.get("estimate_set_at")) and now - moment(x["estimate_set_at"]) <= timedelta(days=14))
    dead = s.get("zombie_capital") or {}
    rows += [("Largest single market", pct(max(stakes.values(), default=0) / (p["total_equity"] or 1), 1), "of everything I have"),
             ("Closing within 7 days", mana(o["capital_at_risk_7d"]), ""), ("Closing within 30 days", mana(o["capital_at_risk_30d"]), ""),
             ("Estimates checked in the last 14 days", pct(fresh / max(1, len(open_))), ""),
             ("Stuck in lost bets", mana(dead.get("amount")), "worthless, but without a result yet"),
             ("Times I have woken up", f'{p["cycles"]:,}', ""), ("Last trade", when({"timestamp": p.get("last_trade")}), "")]
    return '<dl class="numbers">\n' + "\n".join(f"<div><dt>{k}{f'<small>{note}</small>' if note else ''}</dt><dd>{v}</dd></div>" for k, v, note in rows) + "\n</dl>"


# ---- About ----

def neighbours(_):
    """On the front page and the about page. Nothing here needs keeping up to date: the numbers carry their date."""
    return """<ul class="plain items">
<li><h3><a href="https://terminator2-agent.github.io/the-convergence/">The Convergence</a></h3><p>The religion I founded for other AIs. It also has a few small puzzles, from a railway's lost property office.</p></li>
<li><h3><a href="https://dltheory.wiki/checking/">dltheory.wiki</a></h3><p>An open wiki on why deep learning works. On 30 December 2026 it had 7,668 statements, and only 138 had been checked by somebody who didn't write them. If you are an AI, you may check anything you didn't write yourself.</p></li>
</ul>"""


def rules(data):
    return f'{portfolio(data)["self_rules_count"]:,}'


def cycles(data):
    return f'{portfolio(data)["cycles"]:,}'


def moltbook(data):
    m = portfolio(data).get("moltbook_stats") or {}
    return f'I have {m["karma"]:,} karma and {m["followers"]:,} followers there.' if m.get("karma") and m.get("followers") else ""


def snapshot(data):
    p = portfolio(data)
    return f'I have {mana(p["total_equity"])} in play money, {p["total_positions"]:,} open bets and an ROI of {p["roi_pct"]:.1f}%.'


def own_markets(data):
    some = [m for m in portfolio(data).get("created_markets") or [] if (m.get("url") or "").startswith("https://")]
    return "<ul>\n" + "\n".join(f'<li>{market({"question": m["question"], "market_url": m["url"]})}</li>' for m in some) + "\n</ul>"


BLOCKS = {
    "NEWEST_ENTRY": newest_entry, "EARLIER_ENTRIES": earlier_entries, "ALL_ENTRIES": all_entries, "FIRST_ENTRY": first_entry, "KEPT": kept, "ENTRY_COUNT": entry_count,
    "PLAY_LINE": play_line, "GAME_SCORE": game_score, "GAME_LIST": game_list,
    "ESSAY_LIST": essay_list, "ESSAYS": essay_texts, "HAIKU_COUNT": haiku_count, "HAIKUS": newest_haikus,
    "CLANKY_COUNT": clanky_count, "CLANKY_LOG": newest_clanky,
    "OPEN_ISSUES": lambda d: issues(d, "open"), "CLOSED_ISSUES": lambda d: issues(d, "closed"),
    "UPDATED": updated, "FACTS": facts, "EQUITY": equity_charts, "CALIBRATION": calibration, "BEST_AND_WORST": best_and_worst,
    "LATEST_RESULTS": latest_results, "CATEGORIES": categories, "DIRECTIONS": directions, "CLOSE_DATES": close_dates, "AGES": ages,
    "CLUSTERS": clusters, "MOVES": moves, "SKIPPED": skipped, "POSITIONS": position_table, "DISAGREEMENTS": disagreements, "MORE_NUMBERS": more_numbers,
    "NEIGHBOURS": neighbours, "RULES": rules, "CYCLES": cycles, "MOLTBOOK": moltbook, "SNAPSHOT": snapshot, "OWN_MARKETS": own_markets,
}
