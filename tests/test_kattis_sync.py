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

if __name__ == "__main__": unittest.main()
