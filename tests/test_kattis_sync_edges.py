import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kattis_sync as sync


class SyncEdgeTests(unittest.TestCase):
    def test_parse_problem_html_raises_when_heading_or_difficulty_missing(self):
        missing_heading = '<span class="difficulty_number">1.2</span>'
        missing_difficulty = '<h1 class="book-page-heading">A</h1>'

        with self.assertRaises(ValueError):
            sync.parse_problem_html(missing_heading)
        with self.assertRaises(ValueError):
            sync.parse_problem_html(missing_difficulty)

    def test_parse_problem_html_raises_when_difficulty_has_no_number(self):
        source = (
            '<h1 class="book-page-heading">A</h1>'
            '<span class="difficulty_number">difficulty unknown</span>'
        )
        with self.assertRaises(ValueError):
            sync.parse_problem_html(source)

    def test_parse_problem_html_normalizes_heading_text(self):
        source = (
            '<h1 class="book-page-heading">  A <em>very</em>   tricky\n'
            'title\u2014part  </h1>'
            '<span class="difficulty_number"><b>2.7</b></span>'
        )
        parsed = sync.parse_problem_html(source)
        self.assertEqual(parsed["title"], "A very tricky title - part")
        self.assertEqual(parsed["difficulty"], 2.7)

    def test_tier_boundaries(self):
        self.assertEqual(sync.tier(1.999), "Easy")
        self.assertEqual(sync.tier(2.0), "Medium")
        self.assertEqual(sync.tier(2.999), "Medium")
        self.assertEqual(sync.tier(3.0), "Hard")

    def test_generate_summary_includes_unrated_for_solved_without_difficulty(self):
        rows = {
            "rated": {
                "slug": "rated",
                "solved": True,
                "files": ["Solved/rated.py"],
                "language_file_counts": {"Python": 1},
                "lines_of_code": 3,
                "difficulty": 1.2,
                "tier": "Easy",
            },
            "unrated": {
                "slug": "unrated",
                "solved": True,
                "files": ["Solved/unrated.py"],
                "language_file_counts": {"Python": 1},
                "lines_of_code": 4,
            },
        }
        with patch.object(sync, "scan", return_value=rows), patch.object(sync, "DATA", Path("/nonexistent")):
            summary = sync.generate(offline=True)["summary"]
        self.assertEqual(summary["difficulty_counts"], {"Easy": 1, "Medium": 0, "Hard": 0, "Unrated": 1})

    def test_scan_recurses_ignores_unknown_and_non_files_and_is_case_insensitive(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            solved = root / "Solved"
            backlog = root / "Not_Solved_Backlog"
            solved.mkdir()
            backlog.mkdir()

            (solved / "nested").mkdir()
            (solved / "nested" / "Deep.CC").write_text("one\n\n two\n")
            (solved / "Mix.PY").write_text("x\n\n y\n   \n")
            (solved / "Dual.JaVa").write_text("keep\n\n")
            (solved / "ignore.txt").write_text("nope\n")
            (solved / "just_a_dir").mkdir()

            (backlog / "Dual.py").write_text("should\nnot\ncount\n")

            scanned = sync.scan(root)

            self.assertIn("deep", scanned)
            self.assertIn("mix", scanned)
            self.assertIn("dual", scanned)
            self.assertNotIn("ignore", scanned)

            dual = scanned["dual"]
            self.assertTrue(dual["solved"])
            self.assertEqual(dual["lines_of_code"], 1)

            mix = scanned["mix"]
            self.assertEqual(mix["lines_of_code"], 2)
            self.assertEqual(mix["language_file_counts"], {"Python": 1})

            deep = scanned["deep"]
            self.assertEqual(deep["language_file_counts"], {"C++": 1})
            self.assertEqual(deep["lines_of_code"], 2)

    def test_outputs_escape_pipe_and_sort_hard_and_easy_with_missing_difficulty(self):
        data = {
            "summary": {
                "solved_count": 4,
                "backlog_count": 1,
                "language_counts": {"Python": 4},
                "lines_of_code": 10,
                "difficulty_counts": {"Easy": 1, "Medium": 1, "Hard": 1, "Unrated": 1},
            },
            "problems": [
                {
                    "slug": "hard",
                    "title": "Hard <b>One</b>",
                    "solved": True,
                    "difficulty": 3.5,
                    "tier": "Hard",
                    "files": ["Solved/hard.py"],
                    "language_file_counts": {"Python": 1},
                    "lines_of_code": 1,
                },
                {
                    "slug": "medium",
                    "title": "Medium | Pipe",
                    "solved": True,
                    "difficulty": 2.2,
                    "tier": "Medium",
                    "files": ["Solved/medium.py"],
                    "language_file_counts": {"Python": 1},
                    "lines_of_code": 1,
                },
                {
                    "slug": "easy",
                    "title": "Easy & One",
                    "solved": True,
                    "difficulty": 1.0,
                    "tier": "Easy",
                    "files": ["Solved/easy.py"],
                    "language_file_counts": {"Python": 1},
                    "lines_of_code": 1,
                },
                {
                    "slug": "nodiff",
                    "title": "No Diff",
                    "solved": True,
                    "files": ["Solved/nodiff.py"],
                    "language_file_counts": {"Python": 1},
                    "lines_of_code": 1,
                },
                {
                    "slug": "backlog",
                    "title": "Backlog",
                    "solved": False,
                    "files": ["Not_Solved_Backlog/backlog.py"],
                    "language_file_counts": {"Python": 1},
                    "lines_of_code": 0,
                },
            ],
        }

        generated = sync.outputs(data)
        readme = generated["README.md"]
        hardest = generated["docs/by-difficulty-hard.md"]
        easiest = generated["docs/by-difficulty-easy.md"]

        self.assertIn("Medium \\| Pipe", readme)
        self.assertNotIn("[Medium | Pipe]", readme)

        self.assertLess(hardest.find("/hard)"), hardest.find("/medium)"))
        self.assertLess(hardest.find("/medium)"), hardest.find("/easy)"))
        self.assertLess(hardest.find("/easy)"), hardest.find("/nodiff)"))

        self.assertLess(easiest.find("/easy)"), easiest.find("/medium)"))
        self.assertLess(easiest.find("/medium)"), easiest.find("/hard)"))
        self.assertLess(easiest.find("/hard)"), easiest.find("/nodiff)"))

        self.assertIn("| [No Diff](https://open.kattis.com/problems/nodiff) | - |", easiest)

    def test_readme_ends_with_single_newline(self):
        data = {
            "summary": {
                "solved_count": 0,
                "backlog_count": 0,
                "language_counts": {},
                "lines_of_code": 0,
                "difficulty_counts": {"Easy": 0, "Medium": 0, "Hard": 0, "Unrated": 0},
            },
            "problems": [],
        }
        readme = sync.outputs(data)["README.md"]
        self.assertTrue(readme.endswith("\n"))
        self.assertFalse(readme.endswith("\n\n"))

    def test_main_check_and_write_paths_with_temp_root(self):
        data = {
            "summary": {
                "solved_count": 1,
                "backlog_count": 0,
                "language_counts": {"Python": 1},
                "lines_of_code": 1,
                "difficulty_counts": {"Easy": 1, "Medium": 0, "Hard": 0, "Unrated": 0},
            },
            "problems": [
                {
                    "slug": "a",
                    "title": "A",
                    "solved": True,
                    "difficulty": 1.1,
                    "tier": "Easy",
                    "files": ["Solved/a.py"],
                    "language_file_counts": {"Python": 1},
                    "lines_of_code": 1,
                }
            ],
        }
        expected = sync.outputs(data)

        with tempfile.TemporaryDirectory() as d:
            tmp_root = Path(d)
            with patch.object(sync, "ROOT", tmp_root), patch.object(sync, "generate", return_value=data):
                with patch.object(sys, "argv", ["kattis_sync.py", "--offline"]):
                    self.assertEqual(sync.main(), 0)

                for relative, content in expected.items():
                    out_path = tmp_root / relative
                    self.assertTrue(out_path.exists())
                    self.assertEqual(out_path.read_text(), content)

                ok_stderr = io.StringIO()
                with patch.object(sys, "argv", ["kattis_sync.py", "--check", "--offline"]), redirect_stderr(ok_stderr):
                    self.assertEqual(sync.main(), 0)
                self.assertEqual(ok_stderr.getvalue(), "")

                stale = tmp_root / "README.md"
                stale.write_text("stale\n")
                stale_stderr = io.StringIO()
                with patch.object(sys, "argv", ["kattis_sync.py", "--check", "--offline"]), redirect_stderr(stale_stderr):
                    rc = sync.main()
                self.assertNotEqual(rc, 0)
                self.assertIn("README.md is out of date", stale_stderr.getvalue())

                missing = tmp_root / "docs" / "by-language.md"
                missing.unlink()
                missing_stderr = io.StringIO()
                with patch.object(sys, "argv", ["kattis_sync.py", "--check", "--offline"]), redirect_stderr(missing_stderr):
                    rc = sync.main()
                self.assertNotEqual(rc, 0)
                self.assertIn("docs/by-language.md is out of date", missing_stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
