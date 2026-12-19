import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kattis_sync as sync


PROFILE_HTML = """
<div class=\"divider_list-item divider_list-item-first\"><span class=\"info_label\">Rank</span><span class=\"important_text\">2,529</span></div>
<div class=\"divider_list-item\"><span class=\"info_label\">Score</span><span class=\"important_text\">412.3</span></div>
"""

WV_HTML = """
<span class=\"info_label\">Users</span><span class=\"important_text\">56</span>
<table><tbody>
<tr><td>1</td><td><a href=\"/users/kaleb-cole\">Kaleb Cole</a></td></tr>
</tbody></table>
"""

WVU_HTML = """
<span class=\"info_label\">Users</span><span class=\"important_text\">59</span>
<table><tbody>
<tr><td>2</td><td><a href=\"/users/kaleb-cole\">Kaleb Cole</a></td></tr>
</tbody></table>
"""

USA_HTML = """
<span class=\"info_label\">Users</span><span class=\"important_text\">37,960</span>
"""


class SyncTests(unittest.TestCase):
    def test_all_slug_overrides(self):
        expected = {
            "Homework": "heimavinna",
            "Monopoly": "monopol",
            "FourThought": "4thought",
            "AssigningWorkstations": "workstations",
            "HappyHappyPrimePrime": "happyprime",
            "BobbysBet": "bobby",
            "solving_for_carrots": "carrots",
            "Attendence": "attendance2",
            "HelpMeWithTheGame": "helpme",
            "MinimumScalarProduct": "minimumscalar",
            "GoldbachsConjecture": "goldbach2",
            "BiasedStandings": "biased",
            "hissingmicrphone": "hissingmicrophone",
            "coldputerscience": "cold",
            "quadrantselection": "quadrant",
            "rating": "ratingproblems",
            "socks": "color",
            "woes": "wertyu",
        }
        overrides = sync.load_slug_overrides(Path("/does-not-exist.json"))
        for name, slug in expected.items():
            self.assertEqual(sync.slugify(name, overrides), slug)

    def test_difficulty_tiers(self):
        self.assertEqual(sync.tier_for_difficulty(2.79), "Easy")
        self.assertEqual(sync.tier_for_difficulty(2.8), "Medium")
        self.assertEqual(sync.tier_for_difficulty(5.49), "Medium")
        self.assertEqual(sync.tier_for_difficulty(5.5), "Hard")

    def test_problem_parser_single_and_range_and_unescape(self):
        single = (
            '<h1 class="book-page-heading">A &amp; B</h1>'
            '<span class="difficulty_number">3.8</span>'
        )
        ranged = (
            '<h1 class="book-page-heading">Plan\u2014B</h1>'
            '<span class="difficulty_number">1.3 - 1.5</span>'
        )
        parsed_single = sync.parse_problem_html(single)
        parsed_ranged = sync.parse_problem_html(ranged)

        self.assertEqual(parsed_single["title"], "A & B")
        self.assertEqual(parsed_single["difficulty"], 3.8)
        self.assertEqual(parsed_single["difficulty_display"], "3.8")

        self.assertEqual(parsed_ranged["title"], "Plan-B")
        self.assertEqual(parsed_ranged["difficulty"], 1.5)
        self.assertEqual(parsed_ranged["difficulty_display"], "1.3 - 1.5")
        self.assertNotIn("\u2014", parsed_ranged["title"])

    def test_profile_and_leaderboard_parsers(self):
        profile = sync.parse_profile_html(PROFILE_HTML)
        self.assertEqual(profile["global_rank"], 2529)
        self.assertEqual(profile["score"], 412.3)

        self.assertEqual(sync.parse_user_rank_from_table(WV_HTML), 1)
        self.assertEqual(sync.parse_users_total(WV_HTML), 56)
        self.assertEqual(sync.parse_user_rank_from_table(WVU_HTML), 2)
        self.assertEqual(sync.parse_users_total(WVU_HTML), 59)
        self.assertEqual(sync.parse_users_total(USA_HTML), 37960)

    def test_404_slug_handling_keeps_problem_unrated(self):
        problem = {
            "slug": "missing",
            "solved": True,
            "files": ["Solved/Missing.java"],
            "file_entries": [
                {"path": "Solved/Missing.java", "language": "Java", "loc": 10, "solved": True}
            ],
            "language_file_counts": {"Java": 1},
            "lines_of_code": 10,
        }

        with patch.object(sync, "fetch_problem_metadata", side_effect=sync.HTTPError("", 404, "not found", {}, None)):
            enriched = sync.enrich_problem(problem, {}, offline=False)

        self.assertNotIn("difficulty", enriched)
        self.assertNotIn("title", enriched)

    def test_generate_outputs_have_valid_svg_and_markers_without_em_dash(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "Solved").mkdir()
            (root / "Not_Solved_Backlog").mkdir()
            (root / "assets").mkdir()
            (root / "data").mkdir()
            (root / "Solved" / "Homework.java").write_text("line1\nline2\n")
            (root / "Solved" / "Monopoly.java").write_text("line1\n")
            (root / "Solved" / "BiasedStandings.java").write_text("line1\n")
            (root / "Solved" / "Coldputerscience.py").write_text("line1\n")
            (root / "Solved" / "QuadrantSelection.py").write_text("line1\n")
            (root / "Solved" / "Socks.py").write_text("line1\n")
            (root / "Solved" / "Woes.py").write_text("line1\n")
            (root / "Not_Solved_Backlog" / "Foo.java").write_text("line1\n")
            (root / "README.md").write_text("# Kattis Problems\n\n")
            (root / "kattis-slugs.json").write_text(json.dumps(sync.DEFAULT_SLUG_OVERRIDES, indent=2))
            (root / "assets" / "kattis-logo-128.png").write_bytes(b"png-bytes")

            cached = {
                "last_updated": "Dec 18, 2026",
                "profile": {
                    "global_rank": 2529,
                    "score": 412.3,
                    "west_virginia_rank": 1,
                    "west_virginia_total": 56,
                    "wvu_tech_rank": 2,
                    "wvu_tech_total": 59,
                    "usa_ranked_users": 37960,
                },
                "problems": [
                    {"slug": "heimavinna", "title": "Heimavinna", "difficulty": 1.8, "difficulty_display": "1.8", "tier": "Easy"},
                    {"slug": "monopol", "title": "Monopol", "difficulty": 3.4, "difficulty_display": "3.4", "tier": "Medium"},
                    {"slug": "biased", "title": "Biased Standings", "difficulty": 5.7, "difficulty_display": "5.7", "tier": "Hard"},
                    {"slug": "cold", "title": "Cold-puter Science", "difficulty": 1.2, "difficulty_display": "1.2", "tier": "Easy"},
                    {"slug": "quadrant", "title": "Quadrant Selection", "difficulty": 1.3, "difficulty_display": "1.3", "tier": "Easy"},
                    {"slug": "color", "title": "Color", "difficulty": 1.4, "difficulty_display": "1.4", "tier": "Easy"},
                    {"slug": "wertyu", "title": "WERTYU", "difficulty": 1.2, "difficulty_display": "1.2", "tier": "Easy"},
                ],
            }
            (root / "data" / "problems.json").write_text(json.dumps(cached, indent=2, sort_keys=True))

            with patch.object(sync, "ROOT", root), patch.object(sync, "README", root / "README.md"), patch.object(sync, "DATA", root / "data" / "problems.json"), patch.object(sync, "SLUG_OVERRIDES_FILE", root / "kattis-slugs.json"), patch.object(sync, "LOGO_PATH", root / "assets" / "kattis-logo-128.png"):
                generated = sync.outputs(sync.generate(offline=True))

            expected_files = {
                "README.md",
                "data/problems.json",
                "assets/kattis-hero-light.svg",
                "assets/kattis-hero-dark.svg",
                "assets/kattis-rankings-light.svg",
                "assets/kattis-rankings-dark.svg",
            }
            self.assertEqual(set(generated.keys()), expected_files)

            for key, value in generated.items():
                self.assertNotIn("\u2014", value, f"em dash found in {key}")

            self.assertIn("<!-- KATTIS:START -->", generated["README.md"])
            self.assertIn("<!-- KATTIS:END -->", generated["README.md"])
            self.assertTrue(generated["README.md"].startswith("<!-- KATTIS:START -->"))
            self.assertIn("<picture>", generated["README.md"])
            self.assertIn('media="(prefers-color-scheme: dark)"', generated["README.md"])
            self.assertIn('media="(prefers-color-scheme: light)"', generated["README.md"])
            self.assertIn("heimavinna", generated["README.md"])
            self.assertIn("monopol", generated["README.md"])
            self.assertIn("Biased Standings", generated["README.md"])
            self.assertIn("**5.7**", generated["README.md"])
            self.assertRegex(generated["README.md"], r"\|\s*\*\*[0-9]+(?:\.[0-9]+)?\*\*\s*\|")
            self.assertIn("[`", generated["README.md"])

            for svg_name in (
                "assets/kattis-hero-light.svg",
                "assets/kattis-hero-dark.svg",
                "assets/kattis-rankings-light.svg",
                "assets/kattis-rankings-dark.svg",
            ):
                value = generated[svg_name]
                self.assertTrue(value.strip().startswith("<svg"))
                if "light" in svg_name:
                    self.assertIn("#FFBE00", value)
                else:
                    self.assertIn("#E3AD00", value)
                self.assertIn("kattis", value.lower())
                self.assertIn('.sans { font-family: -apple-system', value)
                self.assertIn('.num { font-family: -apple-system', value)
                ET.fromstring(value)
                for match in re.finditer(r"<text\\b[^>]*\\bx=\"([0-9.]+)\"", value):
                    x = float(match.group(1))
                    self.assertLessEqual(x, 840.0, f"text x overflow in {svg_name}: {x}")

            self.assertIn('clipPath id="card-clip-light"', generated["assets/kattis-hero-light.svg"])
            self.assertIn('clipPath id="card-clip-dark"', generated["assets/kattis-hero-dark.svg"])
            self.assertIn('transform="translate(566, 9)"', generated["assets/kattis-hero-light.svg"])
            self.assertIn('x="356" y="13" text-anchor="end"', generated["assets/kattis-rankings-light.svg"])

    def test_apply_readme_block_preserves_surrounding_content(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            readme = root / "README.md"
            readme.write_text(
                "# Existing Header\n\n"
                "before\n"
                "<!-- KATTIS:START -->\n"
                "old generated content\n"
                "<!-- KATTIS:END -->\n"
                "after\n"
            )

            patched = sync.apply_readme_block("new generated content\n", readme)

            self.assertIn("# Existing Header", patched)
            self.assertIn("before", patched)
            self.assertIn("after", patched)
            self.assertIn("new generated content", patched)
            self.assertNotIn("old generated content", patched)

    def test_scan_counts_only_nonblank_lines(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "Solved").mkdir()
            (root / "Not_Solved_Backlog").mkdir()
            (root / "Solved" / "Sample.java").write_text("line1\n\n  \nline2\n")

            rows = sync.scan(root=root, overrides=sync.DEFAULT_SLUG_OVERRIDES)
            self.assertEqual(rows["sample"]["lines_of_code"], 2)
            self.assertEqual(rows["sample"]["file_entries"][0]["loc"], 2)


if __name__ == "__main__":
    unittest.main()
