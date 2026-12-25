import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kattis_sync as sync


class FetchEnrichTests(unittest.TestCase):
    def test_fetch_html_request_and_replacement_decode(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"ok\xff"

        with patch.object(sync, "urlopen", return_value=Response()) as open_url:
            self.assertEqual(sync.fetch_html("https://example.test"), "ok\ufffd")
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "Mozilla/5.0 (Kattis README Sync)")
        self.assertEqual(open_url.call_args.kwargs["timeout"], 30)

    def test_fetch_problem_metadata_url_and_parse(self):
        html = '<h1 class="book-page-heading">Test</h1><span class="difficulty_number">3.2</span>'
        with patch.object(sync, "fetch_html", return_value=html) as fetch:
            self.assertEqual(
                sync.fetch_problem_metadata("test-slug"),
                {"title": "Test", "difficulty": 3.2, "difficulty_display": "3.2"},
            )
        fetch.assert_called_once_with("https://open.kattis.com/problems/test-slug")

    def test_live_profile_fetches_all_pages(self):
        pages = {
            sync.KATTIS_PROFILE_URL: '<div class="divider_list-item divider_list-item-first"><span class="info_label">Rank</span><span class="important_text">2,529</span></div><div class="divider_list-item"><span class="info_label">Score</span><span class="important_text">412.3</span></div>',
            sync.KATTIS_WV_URL: '<span class="info_label">Users</span><span class="important_text">56</span><table><tr><td>1</td><td><a href="/users/kaleb-cole">Kaleb Cole</a></td></tr></table>',
            sync.KATTIS_AFFILIATION_URL: '<span class="info_label">Users</span><span class="important_text">59</span><table><tr><td>2</td><td><a href="/users/kaleb-cole">Kaleb Cole</a></td></tr></table>',
            sync.KATTIS_USA_URL: '<span class="info_label">Users</span><span class="important_text">37,960</span>',
        }
        with patch.object(sync, "fetch_html", side_effect=lambda url: pages[url]) as fetch, patch.object(sync, "format_date_pacific", return_value="fixed"):
            result = sync.fetch_live_profile()
        self.assertEqual(set(result), {"global_rank", "score", "west_virginia_rank", "west_virginia_total", "wvu_tech_rank", "wvu_tech_total", "usa_ranked_users", "last_updated"})
        self.assertEqual(fetch.call_count, 4)
        self.assertEqual(
            result,
            {
                "global_rank": 2529,
                "score": 412.3,
                "west_virginia_rank": 1,
                "west_virginia_total": 56,
                "wvu_tech_rank": 2,
                "wvu_tech_total": 59,
                "usa_ranked_users": 37960,
                "last_updated": "fixed",
            },
        )

    def test_enrich_cache_and_online_merge(self):
        item = {"slug": "sample"}
        with patch.object(sync, "fetch_problem_metadata") as fetch:
            cached_result = sync.enrich_problem(item.copy(), {"title": "Saved", "difficulty": 2.8}, False)
        fetch.assert_not_called()
        self.assertEqual(cached_result["title"], "Saved")
        self.assertEqual(cached_result["difficulty"], 2.8)
        self.assertIsInstance(cached_result["difficulty"], float)
        self.assertEqual(cached_result["tier"], "Medium")
        with patch.object(sync, "fetch_problem_metadata", return_value={"title": "New\u2014Title", "difficulty": "3.4", "difficulty_display": "3.4"}) as fetch:
            result = sync.enrich_problem(item.copy(), {}, False)
        fetch.assert_called_once_with("sample")
        self.assertEqual((result["title"], result["difficulty"], result["tier"]), ("New-Title", 3.4, "Medium"))

    def test_fetch_errors_leave_problem_unrated(self):
        item = {"slug": "sample"}
        for error in (HTTPError("url", 503, "down", {}, None), RuntimeError("down")):
            with self.subTest(error=error), patch.object(sync, "fetch_problem_metadata", side_effect=error), patch.object(sync.sys, "stderr") as stderr:
                result = sync.enrich_problem(item.copy(), {}, False)
            self.assertNotIn("difficulty", result)
            self.assertIn("Metadata unavailable", "".join(call.args[0] for call in stderr.write.call_args_list))

    def test_apply_readme_block_missing_and_without_markers(self):
        with tempfile.TemporaryDirectory() as directory:
            readme = Path(directory) / "README.md"
            expected = f"{sync.README_START}\ncontent\n{sync.README_END}\n"
            self.assertEqual(sync.apply_readme_block("content\n", readme), expected)
            readme.write_text("existing text")
            self.assertEqual(sync.apply_readme_block("content\n", readme), expected)


if __name__ == "__main__":
    unittest.main()
