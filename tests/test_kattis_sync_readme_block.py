import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kattis_sync as sync


class RenderReadmeBlockTests(unittest.TestCase):
    def make_data(self):
        problems = [
            {"solved": True, "difficulty": 9.0, "tier": "Hard", "title": "Zulu", "slug": "zulu", "file_entries": [{"path": "Solved/Zulu.java", "language": "Java", "solved": True, "loc": 10}, {"path": "Solved/Zulu.py", "language": "Python", "solved": True, "loc": 10}]},
            {"solved": True, "difficulty": 9.0, "tier": "Hard", "title": "Alpha", "slug": "alpha", "file_entries": [{"path": "Solved/Alpha.java", "language": "Java", "solved": True, "loc": 10}, {"path": "Solved/Alpha2.java", "language": "Java", "solved": True, "loc": 10}, {"path": "Solved/Alpha.py", "language": "Python", "solved": True, "loc": 10}]},
            {"solved": True, "difficulty": 6.0, "tier": "Medium", "title": "Middle", "slug": "middle", "file_entries": [{"path": "Solved/Middle.java", "language": "Java", "solved": False}, {"path": "Solved/Middle.py", "language": "Python", "solved": True, "loc": 10}]},
            {"solved": False, "difficulty": 10.0, "tier": "Hard", "title": "Unsolved", "slug": "unsolved", "file_entries": []},
            {"solved": True, "tier": "Hard", "title": "Unknown", "slug": "unknown", "file_entries": []},
        ]
        return {"summary": {"solved_count": 4, "total_solved_files": 4, "lines_of_code": 12345}, "problems": problems, "last_updated": "Today"}

    def test_rendered_readme_blocks_and_sorting(self):
        output = sync.render_readme_block(self.make_data())
        self.assertIn("assets/kattis-hero-light.svg", output)
        self.assertIn("assets/kattis-rankings-light.svg", output)
        hardest = output.split("## Hardest Solved", 1)[1].split("## Full Archive", 1)[0]
        self.assertLess(hardest.index("Alpha"), hardest.index("Zulu"))
        self.assertNotIn("Unsolved", hardest)
        self.assertNotIn("Unknown", hardest)
        self.assertIn("Hard Tier Highlights", output)
        self.assertIn("Medium Tier Highlights (1 verified)", output)
        self.assertIn("12,345 LOC", output)
        self.assertIn("Last verified: Today", output)
        self.assertTrue(output.endswith("\n"))
        self.assertFalse(output.endswith("\n\n"))
        java = output.split("<summary>All Java Solutions", 1)[1].split("</details>", 1)[0]
        self.assertLess(java.index("Alpha.java"), java.index("Alpha2.java"))
        self.assertNotIn("Middle.java", java)
        python = output.split("<summary>All Python Solutions", 1)[1].split("</details>", 1)[0]
        self.assertLess(python.index("Alpha.py"), python.index("Middle.py"))

    def test_hard_highlights_omitted_without_hard_solved(self):
        data = self.make_data()
        data["problems"] = [p for p in data["problems"] if p["tier"] != "Hard"]
        output = sync.render_readme_block(data)
        self.assertNotIn("Hard Tier Highlights", output)

    def test_missing_updated_date_uses_unknown(self):
        data = self.make_data()
        del data["last_updated"]
        self.assertIn("Last verified: Unknown", sync.render_readme_block(data))
