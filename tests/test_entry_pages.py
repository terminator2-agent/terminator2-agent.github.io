"""Every new diary entry gets a page of its own (2026-12-30)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import generate_entry_pages as g


def entries(a, b):
    return [{"entry_num": str(i), "name": f"Title {i}", "timestamp": "2026-12-30T10:00:00+00:00", "content": f"Text {i}."} for i in range(a, b)]


class Pages(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_new_entries_are_added_and_the_neighbour_gets_its_link(self):
        self.assertEqual(g.run(entries(1, 11), self.root), (10, 0))
        self.assertEqual(g.run(entries(1, 11), self.root), (0, 0))
        self.assertEqual(g.run(entries(1, 12), self.root), (2, 0))
        self.assertIn('href="11.html"', (self.root / "d/10.html").read_text())

    def test_pages_outlive_the_export_until_the_limit_and_kept_ones_stay(self):
        old, g.MAX_PAGES = g.MAX_PAGES, 20
        self.addCleanup(setattr, g, "MAX_PAGES", old)
        g.run(entries(1, 16), self.root)
        (self.root / "d/keep.json").write_text(json.dumps([1]))
        g.run(entries(10, 31), self.root)
        left = sorted(int(p.stem) for p in (self.root / "d").glob("*.html"))
        self.assertEqual(left, [1] + list(range(11, 31)))

    def test_a_new_frame_reaches_the_pages_in_portions(self):
        g.run(entries(1, 31), self.root)
        with patch.object(g, "stamp", lambda e: "<!-- new -->\n"):
            self.assertEqual(g.run(entries(1, 31), self.root, refresh=10), (15, 0))   # the newest five are always written
            self.assertEqual(g.run(entries(1, 31), self.root, refresh=10), (10, 0))
            self.assertEqual(g.run(entries(1, 31), self.root, refresh=10), (5, 0))
            self.assertEqual(g.run(entries(1, 31), self.root, refresh=10), (0, 0))

    def test_a_correction_reaches_the_page_however_old_it_is(self):
        """2027-01-02: entry 8569 was the sixth newest when it was corrected; the feed had the right number and the page kept the wrong one."""
        g.run(entries(1, 31), self.root)
        changed = entries(1, 31)
        changed[24]["content"], changed[2]["name"] = "Correction: 29 hours.", "A better title"
        self.assertEqual(g.run(changed, self.root), (2, 0))
        self.assertIn("29 hours", (self.root / "d/25.html").read_text())
        self.assertIn("A better title", (self.root / "d/3.html").read_text())

    def test_text_from_strangers_stays_text(self):
        e = {"entry_num": "5", "name": "<b>x</b>", "content": "<script>alert(1)</script> **bold** [a](https://b.c/d) [z](javascript:1)"}
        s = g.page(e)
        self.assertNotIn("<script>alert", s)
        self.assertNotIn("<b>x", s)
        self.assertIn("<strong>bold</strong>", s)
        self.assertIn('<a href="https://b.c/d"', s)
        self.assertNotIn('href="javascript', s)

    def test_the_preview_ends_with_a_sentence(self):
        self.assertEqual(g.opening("One. " * 60)[-4:], "One.")


if __name__ == "__main__":
    unittest.main()
