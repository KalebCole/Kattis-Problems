import locale
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kattis_sync as sync


class FormattingTests(unittest.TestCase):
    def test_sanitize_text(self):
        for value, expected in [(None, "None"), (" a\n b ", "a b"), ("x\u2014y", "x-y")]:
            with self.subTest(value=value):
                self.assertEqual(sync.sanitize_text(value), expected)

    def test_format_number(self):
        for value, expected in [(None, "n/a"), (1234567, "1,234,567"), (-1234, "-1,234")]:
            self.assertEqual(sync.format_number(value), expected)

    def test_format_decimal(self):
        for value, expected in [(None, "n/a"), (3.0, "3"), (3.14, "3.1"), (0.06, "0.1")]:
            self.assertEqual(sync.format_decimal(value), expected)

    def test_format_date_pacific(self):
        previous_locale = locale.setlocale(locale.LC_TIME)
        try:
            locale.setlocale(locale.LC_TIME, "C")
            self.assertRegex(sync.format_date_pacific(), r"^[A-Z][a-z]{2} \d{1,2}, \d{4}$")
        finally:
            locale.setlocale(locale.LC_TIME, previous_locale)

    def test_compute_summary_empty(self):
        result = sync.compute_summary([])
        self.assertEqual(result["total_solved_files"], 0)

    def test_compute_summary_solved_and_backlog(self):
        problems = [
            {"solved": True, "difficulty": 2.0, "tier": "Easy", "file_entries": [
                {"solved": True, "language": "Python", "loc": 12},
                {"solved": True, "language": "C++", "loc": 8},
            ]},
            {"solved": True, "file_entries": [{"solved": False, "language": "Java", "loc": 50}]},
            {"solved": False, "file_entries": [{"solved": True, "language": "Rust", "loc": 99}]},
        ]
        result = sync.compute_summary(problems)
        self.assertEqual(result["solved_count"], 2)
        self.assertEqual(result["backlog_count"], 1)
        self.assertEqual(result["total_solved_files"], 2)
        self.assertEqual(result["language_percentages"], {"C++": 50.0, "Python": 50.0})
        self.assertEqual(result["difficulty_counts"]["Unrated"], 1)
        self.assertEqual(result["dual_language_count"], 1)

    def test_escape_xml(self):
        self.assertEqual(sync.escape_xml('<&>"\''), "&lt;&amp;&gt;&quot;&#x27;")

    def test_markdown_cell(self):
        self.assertEqual(sync.markdown_cell("a|b"), "a\\|b")

    def test_format_problem_difficulty(self):
        for problem, expected in [({"difficulty_display": "2-3"}, "2-3"), ({"difficulty": 2.5}, "2.5"), ({}, "Queued")]:
            self.assertEqual(sync.format_problem_difficulty(problem), expected)

    def test_language_label(self):
        p = {"file_entries": [{"language": "Python", "solved": True}, {"language": "C++", "solved": True}, {"language": "Java", "solved": False}]}
        self.assertEqual(sync.language_label(p), "C++, Python")
        self.assertEqual(sync.language_label({"file_entries": []}), "n/a")

    def test_solution_link(self):
        self.assertEqual(sync.solution_link({"file_entries": []}), "n/a")
        p = {"file_entries": [{"path": "src/a-b.py", "solved": True}]}
        self.assertEqual(sync.solution_link(p), "[`a-b.py`](src/a-b.py)")

    def test_build_problem_table_options(self):
        rows = [{"slug": "foo", "title": "A|B", "difficulty": 2.0, "tier": "Easy", "file_entries": []}]
        included = sync.build_problem_table(rows, bold_difficulty=True)
        self.assertIn("A\\|B", included)
        self.assertIn("**2**", included)
        excluded = sync.build_problem_table(rows, include_tier=False)
        self.assertNotIn("| Tier |", excluded)
        self.assertIn("Queued", sync.build_problem_table([{"slug": "q", "file_entries": []}], bold_difficulty=True))

    def test_build_language_file_table(self):
        p = {"slug": "x", "file_entries": []}
        self.assertIn("| [x](https://open.kattis.com/problems/x) | Queued |", sync.build_language_file_table([(p, {"path": "x.py", "loc": 4})]))

    def test_ensure_no_em_dash(self):
        sync.ensure_no_em_dash({"ok": "plain - hyphen"})
        with self.assertRaises(ValueError):
            sync.ensure_no_em_dash({"bad": "left\u2014right"})
