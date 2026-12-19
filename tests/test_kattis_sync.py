import json
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kattis_sync as sync

class SyncTests(unittest.TestCase):
    def test_overrides_and_normalization(self):
        expected = {"FourThought":"4thought", "AssigningWorkstations":"workstations", "solving_for_carrots":"carrots", "Attendence":"attendance2", "HelpMeWithTheGame":"helpme", "BobbysBet":"bobby", "HappyHappyPrimePrime":"happyprime", "MinimumScalarProduct":"minimumscalar", "GoldbachsConjecture":"goldbach2"}
        for name, slug in expected.items(): self.assertEqual(sync.slugify(name), slug)
        self.assertEqual(sync.slugify("HelloWorld"), "helloworld")

    def test_scan_counts_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for folder in ("Solved", "Not_Solved_Backlog"): (root / folder).mkdir()
            (root / "Solved" / "Foo.java").write_text("a\n\n b\n")
            (root / "Solved" / "foo.py").write_text("x\n")
            (root / "Not_Solved_Backlog" / "Foo.cc").write_text("y\n")
            got = sync.scan(root)["foo"]
            self.assertEqual(got["language_file_counts"], {"Java":1,"Python":1,"C++":1})
            self.assertEqual(got["lines_of_code"], 3)
            self.assertEqual(len(got["files"]), 3)
            self.assertTrue(got["solved"])

    def test_tiers(self):
        self.assertEqual([sync.tier(x) for x in (1.9,2,2.9,3)], ["Easy","Medium","Medium","Hard"])

    def test_html_parser(self):
        prefix = '<h1 class="book-page-heading">A &amp; B</h1>'
        single = prefix + '<span class="self-center whitespace-nowrap difficulty_number difficulty_number-problem_view">3.8</span>'
        ranged = prefix + '<span class="difficulty_number">1.3 - 1.5</span>'
        self.assertEqual(sync.parse_problem_html(single), {"title":"A & B", "difficulty":3.8})
        self.assertEqual(sync.parse_problem_html(ranged)["difficulty"], 1.5)

    def test_summary_counts(self):
        from unittest.mock import patch
        rows = [
            {"slug":"a", "solved":True, "language_file_counts":{"Java":2,"Python":1}, "lines_of_code":7, "tier":"Easy", "files":[]},
            {"slug":"b", "solved":True, "language_file_counts":{"Java":1}, "lines_of_code":4, "files":[]},
            {"slug":"c", "solved":False, "language_file_counts":{"Python":1}, "lines_of_code":0, "files":[]},
        ]
        with patch.object(sync, "scan", return_value={r["slug"]:r for r in rows}), patch.object(sync, "DATA", Path("/nonexistent/kattis-data.json")):
            result = sync.generate(offline=True)["summary"]
        self.assertEqual(result, {"solved_count":2,"backlog_count":1,"language_counts":{"Java":3,"Python":1},"lines_of_code":11,"difficulty_counts":{"Easy":1,"Medium":0,"Hard":0,"Unrated":1}})

if __name__ == "__main__": unittest.main()
