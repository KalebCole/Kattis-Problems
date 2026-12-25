import base64
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kattis_sync as sync


class LoadingAndSvgTests(unittest.TestCase):
    def test_slug_override_loading_and_copy(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            missing = sync.load_slug_overrides(Path(temp_dir) / "missing.json")
            self.assertEqual(missing, sync.DEFAULT_SLUG_OVERRIDES)
            missing["new"] = "value"
            self.assertNotIn("new", sync.DEFAULT_SLUG_OVERRIDES)
            path = Path(temp_dir) / "overrides.json"
            path.write_text(json.dumps({"123": 456, "homework": "custom"}))
            loaded = sync.load_slug_overrides(path)
            self.assertEqual(loaded["123"], "456")
            self.assertEqual(loaded["homework"], "custom")
            self.assertEqual(sync.slugify("Homework", loaded), "custom")
            self.assertIn("monopoly", loaded)
            self.assertEqual(loaded["monopoly"], sync.DEFAULT_SLUG_OVERRIDES["monopoly"])

    def test_slugify_explicit_overrides_camel_case_and_punctuation(self):
        self.assertEqual(sync.slugify("CustomName", {"customname": "mapped"}), "mapped")
        self.assertEqual(sync.slugify("camelCase"), "camelcase")
        self.assertEqual(sync.slugify("Hello, World!"), "helloworld")

    def test_cached_data_and_logo(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "cache.json"
            self.assertEqual(sync.load_cached_data(path), {})
            path.write_text('{"ok": true}')
            self.assertEqual(sync.load_cached_data(path), {"ok": True})
            logo = Path(temp_dir) / "logo.png"
            logo.write_bytes(b"png-bytes")
            uri = sync.load_logo_data_uri(logo)
            self.assertTrue(uri.startswith("data:image/png;base64,"))
            self.assertEqual(base64.b64decode(uri.split(",", 1)[1]), b"png-bytes")

    def test_offline_enrichment_uses_cached_fields(self):
        item = {"slug": "example"}
        cached = {"title": "Example", "difficulty": 3.2, "difficulty_display": "3.2", "tier": "Medium"}
        with patch.object(sync, "fetch_problem_metadata", side_effect=AssertionError("network called")):
            result = sync.enrich_problem(item, cached, offline=True)
        self.assertEqual(result["title"], "Example")
        self.assertEqual(result["difficulty"], 3.2)
        self.assertEqual(result["tier"], "Medium")

    def test_user_parsers(self):
        self.assertEqual(sync.parse_users_total('<span class="info_label">Users</span><span class="important_text">12,345</span>'), 12345)
        self.assertEqual(sync.parse_user_rank_from_table('<tr><td>1,234</td><td><a href="/users/kaleb-cole">User</a></td></tr>'), 1234)
        with self.assertRaises(ValueError):
            sync.parse_users_total("<p>no users</p>")

    def test_info_label_value(self):
        self.assertEqual(sync.parse_info_label_value('<span class="info_label">Score</span><span class="important_text">99</span>', "Score"), "99")

    def test_svg_themes_parse_and_use_surface_colors(self):
        data = {
            "last_updated": "Dec 18, 2026",
            "profile": {"global_rank": 2529, "score": 412.3, "west_virginia_rank": 1, "west_virginia_total": 56, "wvu_tech_rank": 2, "wvu_tech_total": 59, "usa_ranked_users": 37960},
            "problems": [{"slug": "example", "title": "Example", "solved": True, "difficulty": 3.2, "difficulty_display": "3.2"}],
            "summary": {"solved_count": 1, "total_solved_files": 1, "backlog_count": 0, "lines_of_code": 10, "language_counts": {"Java": 1}, "language_percentages": {"Java": 100.0}, "dual_language_count": 0, "verified_solved_count": 1, "difficulty_counts": {"Easy": 1, "Medium": 0, "Hard": 0, "Unrated": 0}},
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            logo = Path(temp_dir) / "logo.png"
            logo.write_bytes(b"logo")
            with patch.object(sync, "LOGO_PATH", logo):
                for dark, surface in ((True, "#161B22"), (False, "#FFFFFF")):
                    for svg in (sync.create_hero_svg(data, dark), sync.create_rankings_svg(data, dark)):
                        ET.fromstring(svg)
                        self.assertIn(surface, svg)
                        self.assertNotIn("\u2014", svg)
