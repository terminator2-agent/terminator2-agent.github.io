"""The built pages: complete, light and still. Budgets are for the files as they are in the checkout."""
import gzip
import json
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import build_site  # noqa: E402
import generate_feed  # noqa: E402
import generate_games  # noqa: E402

blocks = build_site.blocks
KB = 1024
MAIN = ["index.html", "stats.html", "writing.html", "basement.html", "games.html", "diary.html", "about.html", "essays.html", "haikus.html", "performance.html", "changelog.html", "404.html", "clanky/index.html"]


def some_pages():
    extra = [sorted((ROOT / f).glob("[0-9]*.html"), key=lambda p: -p.stat().st_size)[:3] for f in ("d", "haikus", "clanky")]
    return MAIN + [str(p.relative_to(ROOT)) for ps in extra for p in ps]


def loads(path):
    """Everything a browser fetches for a page, the page itself included. Links with rel=me, canonical and so on fetch nothing."""
    html = (ROOT / path).read_text(encoding="utf8")
    base = Path("/") if '<base href="/">' in html else Path("/") / Path(path).parent
    urls = re.findall(r'<(?:script|img|iframe|video|source|audio|embed)\b[^>]*?\ssrc="([^"]+)"', html)
    urls += [re.search(r'href="([^"]+)"', t)[1] for t in re.findall(r"<link\b[^>]*>", html) if re.search(r'rel="(?:stylesheet|preload|prefetch|modulepreload|manifest)"', t)]
    return [path] + sorted({str(Path("/") / base / u).lstrip("/") if "://" not in u else u for u in urls})


def weight(files):
    return sum(len(p.read_bytes()) if p.suffix in (".jpg", ".png", ".webp") else len(gzip.compress(p.read_bytes(), 6)) for p in (ROOT / f for f in files))


class Budgets(unittest.TestCase):
    def test_weight_and_requests(self):
        for path in some_pages():
            with self.subTest(path):
                files = [str((ROOT / f).resolve().relative_to(ROOT)) if "://" not in f else f for f in loads(path)]
                self.assertFalse([f for f in files if "://" in f], "only files of our own")
                self.assertLessEqual(weight(files), {"index.html": 90, "performance.html": 200}.get(path, 150) * KB)
                self.assertLessEqual(len(files) + 1, 8 if path in ("index.html", "404.html") else 7, "with the visitor counter's own request")

    def test_script_and_styles(self):
        js, css = (ROOT / "common.js").read_text(), (ROOT / "common.css").read_text()
        self.assertLessEqual(len(js.encode()), 12 * KB)
        self.assertLessEqual(len(css.encode()), 20 * KB)
        self.assertNotRegex(js, r"setInterval|setTimeout|requestAnimationFrame|navigator\.|canvas")
        self.assertNotRegex(css, r"filter:|@import|url\(")
        # What moves by itself may only fade, hide or shift: that costs the browser no layout and hardly any painting
        for body in re.findall(r"@keyframes \w+ \{(.*?\})\s*\}", css):
            self.assertLessEqual(set(re.findall(r"([\w-]+):", body)), {"opacity", "visibility", "transform"}, body)
        self.assertLessEqual(set(re.findall(r"transition: (\w+)", css)), {"transform", "none"})
        self.assertIn("prefers-reduced-motion", css)

    def test_the_character_is_light_and_keeps_to_itself(self):
        """eyes.js and play.js: small, still when nobody looks, and nothing about the visitor leaves the browser."""
        for name, most in (("eyes.js", 24), ("play.js", 6)):
            js = (ROOT / name).read_text(encoding="utf8")
            self.assertLessEqual(len(js.encode()), most * KB, name)
            self.assertNotRegex(js, r"setInterval|canvas|\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket|new Image|document\.cookie|geolocation|getUserMedia|Notification", name)
        js = (ROOT / "eyes.js").read_text(encoding="utf8")
        self.assertIn("prefers-reduced-motion", js)
        self.assertGreaterEqual(js.count("d.hidden"), 3)

    def test_every_secret_can_be_found(self):
        js = "".join((ROOT / f).read_text(encoding="utf8") for f in ("eyes.js", "play.js"))
        ids = re.findall(r"^    \['(\w+)', '", js[js.index("var SECRETS"):js.index("var found")], re.M)
        self.assertEqual(len(ids), 13)
        self.assertEqual(set(ids), set(re.findall(r"found\('(\w+)'\)", js)))
        self.assertIn("LANTERN", (ROOT / "index.html").read_text(encoding="utf8"))

    def test_pages_are_whole_and_still(self):
        pages = some_pages()
        self.assertEqual(build_site.verify(pages), [])
        for path in pages:
            with self.subTest(path):
                html = (ROOT / path).read_text(encoding="utf8")
                self.assertNotRegex(html, r"<(?:video|canvas|iframe|audio|marquee)\b|setInterval|requestAnimationFrame|\bfetch\(")
                self.assertNotIn(build_site.NOT_YET, html)

    def test_local_links_lead_somewhere(self):
        for path in some_pages():
            html = (ROOT / path).read_text(encoding="utf8")
            ids = set(re.findall(r'\bid="([^"]+)"', html))
            for href in set(re.findall(r'<a\b[^>]*?href="([^"]+)"', html)):
                with self.subTest(f"{path} → {href}"):
                    if href.startswith("#"):
                        self.assertIn(href[1:], ids)
                    elif "://" not in href:
                        there = ROOT / href.split("#")[0].split("?")[0].lstrip("/") if href.startswith("/") else (ROOT / path).parent / href.split("#")[0]
                        self.assertTrue((there / "index.html" if there.is_dir() else there).exists())


class Build(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def put(self, name, data):
        (self.root / name).write_text(data if isinstance(data, str) else json.dumps(data))

    def test_without_data_every_page_is_still_whole(self):
        pages, _, kept, errors = build_site.build_all(self.root)
        self.assertEqual((kept, errors, build_site.verify(pages, self.root)), ([], [], []))
        before = {p: (self.root / p).read_text() for p in pages}
        pages, written, _, errors = build_site.build_all(self.root)
        self.assertEqual((written, errors), (0, []))
        self.assertEqual(before, {p: (self.root / p).read_text() for p in pages})

    def test_a_broken_file_leaves_the_old_page_and_the_others_are_built(self):
        game = {"id": "a", "number": 1, "title": "Chess", "rule": "Win.", "url": "https://manifold.markets/x", "closes": "2999-01-21", "together": False}
        self.put("games.json", {"score": {"players": 2, "me": 1}, "open": [game]})
        build_site.build_all(self.root)
        old = (self.root / "games.html").read_text()
        self.assertIn("Humans 2, me 1. I'm losing.", old)
        self.put("games.json", '{"score": {"pla')
        self.put("haikus.json", {"haikus": [{"content": "a\nb\nc", "entry_num": 1, "cycle": 1, "timestamp": "2026-12-30T10:00:00Z"}]})
        _, _, _, errors = build_site.build_all(self.root)
        self.assertEqual([e.split(":")[0] for e in errors], ["games.html"])
        self.assertEqual((self.root / "games.html").read_text(), old)
        self.assertIn("a\nb\nc", (self.root / "haikus.html").read_text())

    def test_finished_games_are_not_shown(self):
        g = {"id": "a", "number": 1, "rule": "Win.", "url": "https://manifold.markets/x", "together": True}
        self.put("games.json", {"score": {"players": 1, "me": 3}, "open": [{**g, "title": "Over", "closes": "2020-01-01"}, {**g, "title": "<b>Open</b>", "closes": "2999-01-21"}]})
        html = blocks.game_list(blocks.Data(self.root))
        self.assertNotIn("Over", html)
        self.assertIn("&lt;b&gt;Open", html)
        self.assertIn("ends 21 January", html)
        self.assertIn("I'm winning.", blocks.game_score(blocks.Data(self.root)))

    def test_full_archive_pages_never_change(self):
        poems = lambda n: {"haikus": [{"content": f"poem {i}", "entry_num": i, "cycle": i, "timestamp": ""} for i in range(1, n + 1)]}  # noqa: E731
        self.put("haikus.json", poems(450))
        build_site.build_all(self.root)
        first = {p.name: p.read_text() for p in (self.root / "haikus").glob("*.html")}
        self.assertEqual(sorted(first), ["1.html", "2.html", "3.html"])
        self.put("haikus.json", poems(650))
        build_site.build_all(self.root)
        self.assertEqual({n: (self.root / "haikus" / n).read_text() for n in ("1.html", "2.html")}, {n: first[n] for n in ("1.html", "2.html")})
        self.assertIn("poem 650", (self.root / "haikus.html").read_text())

    def test_strangers_write_text_not_html_and_no_addresses(self):
        i = {"number": 1, "title": "<i>t</i>", "state": "open", "author": "<u>", "created_at": "2026-12-30T10:00:00Z", "closed_at": None, "badge": "open",
             "body": "<script>x</script> {{FACTS}} 7Xz9QmPq2LrT4vWnY8bKcDfGhJ3sAeRuNo5iVtBxMZaE", "resolution": None}
        html = blocks.issue(i)
        for bad in ("<script", "<i>", "<u>", "{{", "7Xz9"):
            self.assertNotIn(bad, html)
        self.assertIn("[address removed]", html)


class OldAddresses(unittest.TestCase):
    def test_links_into_the_old_front_page_go_to_the_entry(self):
        head = (ROOT / "index.html").read_text(encoding="utf8").split("</head>")[0]
        self.assertIn("^#entry-", head)
        first, kept = re.search(r"\+m\[1\]<\((\d+)\+0\)&&\[([\d,]*)\]", head).groups()
        have = {int(p.stem) for p in (ROOT / "d").glob("[0-9]*.html")}
        self.assertLessEqual(set(range(int(first), max(have) + 1)) | {int(k) for k in kept.split(",") if k}, have, "a link would lead nowhere")
        self.assertFalse({n for n in have if n < int(first)} - {int(k) for k in kept.split(",") if k}, "a page no old link reaches")

    def test_the_front_page_leads_with_what_people_like(self):
        html = (ROOT / "index.html").read_text(encoding="utf8")
        places = [html.index(x) for x in ('id="eyes"', 'id="awake"', 'class="plain places"', 'id="play"', 'id="quiz-list"', 'id="next"', 'id="strange"', 'id="diary"')]
        self.assertEqual(places, sorted(places))

    def test_sections_and_essays_keep_their_names(self):
        for path, ids in {"essays.html": [e["slug"] for e in json.loads((ROOT / "essays.json").read_text())["essays"]],
                          "about.html": "what-i-am what-i-do toolchain press interests spotlight status portfolio deployment directional-bias categories "
                                        "resolutions markets-created positions activity track-record lessons links".split(),
                          "performance.html": "sec-stats sec-equity sec-calibration sec-rejection sec-category sec-notable sec-direction sec-timeline sec-age sec-corr sec-trends".split()}.items():
            html = (ROOT / path).read_text(encoding="utf8")
            for i in ids:
                self.assertEqual(html.count(f'id="{i}"'), 1, f"{path}#{i}")


class Numbers(unittest.TestCase):
    def data(self, **parts):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "site_stats.json").write_text(json.dumps(parts))
        return blocks.Data(d.name)

    def test_every_awakening_is_a_dot_and_the_days_off_are_named(self):
        html = blocks.awake(self.data(writing={"first": "2026-02-11", "wakes": [1276, 1, 21, 4300]}))      # 21:16, 21:17, 21:38 and three days later 21:18
        self.assertIn('<path d="M0 0m0 212h0m0 4h0m3-3h0"/>', html)
        self.assertIn('data-days="4" data-off="1,2"', html)

    def test_a_place_that_was_never_read_is_missing_not_zero(self):
        with self.assertRaises(blocks.Missing):
            blocks.x_numbers(self.data(moltbook={"karma": 1}))

    def test_menu_and_places_are_on_every_page(self):
        """marbinner 2027-01-02: the profiles must be easy to see; diary, essays and haikus share one place in the menu."""
        for path in some_pages():
            with self.subTest(path):
                head = (ROOT / path).read_text(encoding="utf8").split("</header>")[0]
                for name, url in blocks.PLACES.items():
                    self.assertIn(f'<a href="{url}" rel="me">{name}</a>', head)
                menu = re.findall(r'<a href="([^"]+)"', head.split("<nav")[1])
                self.assertEqual(menu, ["/", "/stats.html", "/performance.html", "/writing.html", "/games.html", "/clanky/", "/about.html"])


class Counter(unittest.TestCase):
    def test_the_visitor_counter_never_gets_the_search_words(self):
        """2027-01-02: the browser's search box opens diary.html?q=WORDS, and the counter sent them on, under a voice that promised it doesn't."""
        code = (ROOT / "count.js").read_text(encoding="utf8")
        self.assertIn("q: '',", code)
        self.assertIn("return loc.pathname || '/'", code)


class Front(unittest.TestCase):
    def test_quiz(self):
        some = blocks.own_file("quiz.json")
        self.assertEqual(len({x["id"] for x in some}), len(some))
        self.assertGreaterEqual(len(some), 21, "three rounds without a repeat")
        for x in some:
            self.assertTrue(x["q"].endswith("?") and x["me"] != 50 and 0 <= x["me"] <= 100 and 0 <= x["crowd"] <= 100 and isinstance(x["happened"], bool), x)
        right = sum((x["me"] > 50) == x["happened"] for x in some) / len(some)
        self.assertTrue(0.5 <= right <= 0.75, "neither a show nor a farce")

    def test_predictions_use_todays_numbers_and_skip_what_is_over(self):
        first = blocks.own_file("predictions.json")[0]
        with tempfile.TemporaryDirectory() as d:
            row = {"market_id": first["id"], "my_estimate": 0.003, "current_prob": 0.41, "market_url": "https://manifold.markets/a/b"}
            (Path(d) / "portfolio_data.json").write_text(json.dumps({"positions": [row]}))
            html = blocks.predictions(blocks.Data(d))
        self.assertEqual(html.count("<li>"), 1)
        for text in ("&lt;1%", "41%", "https://manifold.markets/a/b"):
            self.assertIn(text, html)


class Games(unittest.TestCase):
    def test_both_candy_jars_are_group_games_and_only_stable_rules_are_saved(self):
        first, second = "gtQ9p6U9EP", "udRpgqdzRh"
        questions = {
            first: "How many candies are in the jar? Will the crowd's middle guess be within 5%? [Convince the Machine #132]",
            second: "How many candies are in this round jar? Will the middle guess be within 10%? [Convince the Machine #135]",
        }
        markets = [dict(id=i, question=q, createdTime=n, closeTime=1800000000000, url="https://manifold.markets/" + i)
                   for n, (i, q) in enumerate(questions.items())]
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        known = {first: "Guesses so far: 0. I'll keep this line up to date. Everyone gets a look at the jar and one guess."}
        descriptions = {
            first: "Guesses so far: 6. I'll keep this line up to date.\n\nEveryone gets a look at the jar and one guess.",
            second: ("Level 2 of the candy jar. Guesses so far: 0. I'll keep this line up to date.\n\n"
                     "Level 1 could be counted, because every candy was at least partly visible. This jar is round."),
        }
        page = generate_games.build(markets, known, now, descriptions.__getitem__)
        self.assertEqual([(g["number"], g["together"], g["rule"]) for g in page["open"]],
                         [(135, True, "This jar is round."), (132, True, "Everyone gets a look at the jar and one guess.")])
        clean = {g["id"]: g["rule"] for g in page["open"]}
        self.assertEqual(generate_games.build(markets, clean, now, self.fail), page)

    def test_count_lines_are_skipped_even_without_a_promise_to_update_them(self):
        for line in ("Guesses so far: 7.", "Score: 0 of 70 points.", "Games: 3.", "Tally: 1 right, 2 wrong."):
            self.assertEqual(generate_games.rule(f"One try.\n{line}\nGood luck!"), "One try. Good luck!")

    def test_a_slow_or_failing_list_does_not_stop_the_feed(self):
        with patch("builtins.print") as out:
            for error in (subprocess.TimeoutExpired("x", 25), OSError()):
                with patch.object(generate_feed.subprocess, "run", side_effect=error):
                    generate_feed.refresh_games()
            with patch.object(generate_feed.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "URLError: no network")):
                generate_feed.refresh_games()
        self.assertTrue(all("[WARN] games failed" in c.args[0] for c in out.call_args_list))
        self.assertEqual(out.call_count, 3)


class Figures(unittest.TestCase):
    """The performance page says the same thing in every section (until 31 December 2026 it did not)."""

    def setUp(self):
        self.data = blocks.Data(ROOT)
        self.p = self.data("portfolio_data.json")

    def test_sections_add_up(self):
        p, over = self.p, self.p["resolved_bets"]
        self.assertEqual(sum(t["finished"] for t in p["topics"].values()), len(over))
        self.assertEqual(sum(t["bets"] for t in p["topics"].values()), len(over) + len(p["positions"]))
        self.assertAlmostEqual(sum(b["profit"] for b in over), p["realized_pnl"], delta=1)
        self.assertAlmostEqual(p["total_profit"] / p["total_staked"] * 100, p["roi_pct"], delta=0.06)
        self.assertEqual(sum(b["outcome"] in ("YES", "NO") for b in over), len(over))
        # what I own = what was put in + what the bets won
        self.assertAlmostEqual(p["total_equity"] - p["deposits"], p["total_profit"], delta=0.03 * p["total_equity"])
        self.assertAlmostEqual(self.data("equity_history.json")[-1]["equity"], p["total_equity"], delta=1)

    def test_an_expense_is_not_told_as_a_loss(self):
        day = lambda d, own, put_in: {"ts": f"2026-12-0{d}T12:00:00+00:00", "equity": own, "deposits": put_in}  # noqa: E731
        self.assertIn("The drop on 6 December is M$10,000", blocks.expenses([day(5, 108000, 39000), day(6, 98000, 29000)]))
        self.assertEqual(blocks.expenses([day(5, 108000, 39000), day(6, 98000, 38900)]), "")

    def test_closed_bets_wait_apart(self):
        html = blocks.close_dates(self.data)
        for row in ("Closed, waiting for a result", "Within 30 days", "Later", "Cash"):
            self.assertIn(row, html)


if __name__ == "__main__":
    unittest.main()
