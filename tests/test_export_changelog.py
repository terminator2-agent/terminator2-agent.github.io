import json
import unittest
from unittest.mock import patch

import export_changelog as export


class Changelog(unittest.TestCase):
    def test_batch_keeps_latest_agent_comment_and_existing_sanitization(self):
        agent = {"login": "terminator2-agent"}
        issues = [
            {"number": 2, "comments": [{"author": None, "body": "absent"}]},
            {"number": 4, "body": "untrusted", "comments": [
                {"author": agent, "body": "old"},
                {"author": agent, "body": "  first\r\n" + "é" * 510},
                {"author": {"login": "else"}, "body": "newer"},
            ]},
        ]
        with patch.object(export, "run_gh", return_value=json.dumps(issues)) as gh, \
                patch.object(export, "write_atomic") as write, patch("builtins.print"):
            export.main()
        gh.assert_called_once()
        args = gh.call_args.args[0]
        self.assertIn("comments", args[args.index("--json") + 1].split(","))
        first, second = write.call_args.args[1]["issues"]
        self.assertEqual(first["resolution"], "first\n" + "é" * 494)
        self.assertEqual(first["body"], export.INJECTION_DESCRIPTION)
        self.assertEqual(first["badge"], "rejected")
        self.assertIsNone(second["resolution"])

    def test_blank_or_null_latest_comment_does_not_resurrect_old_resolution(self):
        for body in ("  ", "null", None):
            thread = [{"author": {"login": "terminator2-agent"}, "body": text}
                      for text in ("old", body)]
            self.assertIsNone(export.issue_resolution({"comments": thread}))

    def test_full_page_or_missing_thread_uses_paginated_lookup(self):
        with patch.object(export, "fetch_resolution", return_value="last page") as view:
            for issue in ({"number": 12}, {"number": 12, "comments": [{}] * 100}):
                self.assertEqual(export.issue_resolution(issue), "last page")
            self.assertIsNone(export.issue_resolution({"number": 12, "comments": []}))
        self.assertEqual(view.call_count, 2)

    def test_failed_fallback_does_not_publish_partial_results(self):
        with patch.object(export, "fetch_issues", return_value=[{"number": 1}]), \
                patch.object(export, "fetch_resolution", side_effect=SystemExit(1)), \
                patch.object(export, "write_atomic") as write, self.assertRaises(SystemExit):
            export.main()
        write.assert_not_called()
