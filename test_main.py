import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import requests

import main


SAMPLE = (Path(__file__).parent / "examples/page.html").read_text(encoding="utf-8")


class ListingTests(TestCase):
    def test_missing_answer_is_not_a_homepage(self):
        row, = main.parse_page(SAMPLE, 7)
        self.assertEqual(row["page"], 7)
        self.assertEqual(row["學校名稱"], "範例國小")
        self.assertEqual(row["下載試卷"], "https://exam.naer.edu.tw/example/question.pdf")
        self.assertIsNone(row["下載答案"])

    def test_answer_only_on_first_row_with_no_header(self):
        html = "<table><tr>" + "<td>test</td>" * 9 + (
            "<td></td><td><a href='a.pdf'>答案</a></td></tr></table>"
        )
        row, = main.parse_page(html, 1)
        self.assertIsNone(row["下載試卷"])
        self.assertEqual(row["下載答案"], "https://exam.naer.edu.tw/a.pdf")

    def test_unrelated_navigation_is_ignored(self):
        nav = "<table><tr><td>導覽</td></tr></table>"
        self.assertEqual(main.parse_page(nav + SAMPLE, 1), main.parse_page(SAMPLE, 1))

    def test_rejects_partial_or_missing_listings(self):
        for html in [
            "<h1>Temporarily unavailable</h1>",
            SAMPLE.replace("/example/question.pdf", "#"),
            SAMPLE.replace("/example/question.pdf", ""),
            SAMPLE.replace("</table>", "<tr><td>截斷</td></tr></table>"),
        ]:
            with self.subTest(html=html), self.assertRaises(ValueError):
                main.parse_page(html, 1)


@patch("main.requests.post")
class CheckpointTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data.json"

    @staticmethod
    def response(status=200):
        result = requests.Response()
        result.status_code = status
        result._content = SAMPLE.encode()
        return result

    def test_stops_and_retries_missing_pages_only(self, post):
        post.side_effect = [self.response(), self.response(503), self.response(), self.response()]
        with self.assertRaisesRegex(RuntimeError, "page 2"):
            main.collect(1, 3, self.path, delay=0)
        self.assertEqual(len(json.loads(self.path.read_bytes())), 1)
        main.collect(1, 3, self.path, delay=0)
        main.collect(1, 3, self.path, delay=0)
        self.assertEqual([c.kwargs["data"]["page"] for c in post.call_args_list], [1, 2, 2, 3])
        self.assertTrue(all(c.kwargs["timeout"] for c in post.call_args_list))

    def test_repairs_hole_and_can_refresh_one_page(self, post):
        rows = main.parse_page(SAMPLE, 3) + main.parse_page(SAMPLE, 1)
        self.path.write_text(json.dumps(rows), encoding="utf-8")
        post.return_value = self.response()
        main.collect(1, 3, self.path)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.kwargs["data"]["page"], 2)
        main.collect(1, 1, self.path, refresh=True)
        self.assertEqual([r["page"] for r in json.loads(self.path.read_bytes())], [1, 2, 3])

    def test_preserves_last_checkpoint_if_replace_fails(self, post):
        post.return_value = self.response()
        self.path.write_text("[]", encoding="utf-8")
        with patch.object(Path, "replace", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(RuntimeError, "disk full"):
                main.collect(1, 1, self.path)
        self.assertEqual(self.path.read_bytes(), b"[]")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_rejects_invalid_checkpoint_before_requests(self, post):
        for original in [b"oops", b"{}", b'[{"page": 3}]', b'[null]']:
            self.path.write_bytes(original)
            with self.assertRaises(ValueError):
                main.collect(1, 3, self.path)
            self.assertEqual(self.path.read_bytes(), original)
        post.assert_not_called()
