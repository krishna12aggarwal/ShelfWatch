import csv
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shelfwatch.cli import main
from shelfwatch.crawler import START, parse_page

CARD = """<article class="product_pod"><h3><a title="A &amp; B" href="book/index.html">A…</a></h3>
<p class="star-rating Three"></p><p class="price_color">£10.05</p>
<p class="availability"> In stock </p></article>"""


class ShelfWatchTests(unittest.TestCase):
    def test_markup_and_pagination(self):
        books, following = parse_page(CARD + '<li class="next"><a href="page-2.html">Next</a></li>', START)
        self.assertEqual(following, START.replace("page-1", "page-2"))
        self.assertEqual((books[0].title, books[0].price_pence, books[0].stars), ("A & B", 1005, 3))
        self.assertTrue(books[0].url.endswith("/catalogue/book/index.html"))

    def test_invalid_markup_is_rejected(self):
        for html in ("", CARD.replace("£10.05", "unknown"), CARD.replace("book/index.html", "https://example.org/")):
            with self.subTest(html=html), self.assertRaises(ValueError):
                parse_page(html, START)

    def test_snapshot_lifecycle(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()):
            root = Path(directory)
            args = ["--db", str(root / "test.db")]
            for html in (CARD, CARD.replace("£10.05", "£9.50")):
                books, _ = parse_page(html, START)
                with patch("shelfwatch.cli.crawl", return_value=(books, 1, True)):
                    self.assertEqual(main(args + ["crawl"]), 0)
            with patch("shelfwatch.cli.crawl", side_effect=ValueError("broken page")):
                self.assertEqual(main(args + ["crawl"]), 1)
            self.assertEqual(main(args + ["diff"]), 0)
            self.assertIn("Snapshot 1 → 2", output.getvalue())
            self.assertIn("price £10.05 → £9.50", output.getvalue())
            for ext in ("json", "csv"):
                path = root / f"books.{ext}"
                self.assertEqual(main(args + ["export", str(path)]), 0)
                with path.open(encoding="utf-8") as file:
                    records = json.load(file) if ext == "json" else list(csv.DictReader(file))
                self.assertEqual(records[0]["price_gbp"], "9.50")
                self.assertEqual(main(args + ["export", str(path)]), 1)
