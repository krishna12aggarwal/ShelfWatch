from contextlib import closing, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bs4 import BeautifulSoup

from shelfwatch.cli import compare
from shelfwatch.crawler import Book, parse_details
from shelfwatch.report import write_report
from shelfwatch.store import connect, save

PRODUCT = """<ul class="breadcrumb"><li><a>Home</a></li><li><a>Books</a></li>
<li><a>Travel</a></li></ul><table class="table-striped"><tr><th>UPC</th><td>a123</td></tr>
<tr><th>Availability</th><td>In stock (12 available)</td></tr></table>"""


class ReportTests(unittest.TestCase):
    def test_detail_parsing(self):
        self.assertEqual(parse_details(PRODUCT, "book"), ("a123", "Travel", 12))
        empty = PRODUCT.replace("In stock (12 available)", "Out of stock")
        self.assertEqual(parse_details(empty, "book")[2], 0)
        with self.assertRaises(ValueError):
            parse_details(PRODUCT.replace("12 available", "unknown"), "book")

    def test_history_and_enriched_diff(self):
        with TemporaryDirectory() as tmp, closing(connect(":memory:")) as db:
            book = Book("book", "<script>Title</script>", 1099, 4, "In stock")
            save(db, [book], 1, True)
            second = save(db, [book], 1, True, {"book": ("a123", "Travel", 12)})
            save(db, [replace(book, price_pence=899)], 1, True, {"book": ("a123", "Travel", 5)})
            with redirect_stdout(StringIO()) as output:
                compare(db)
            self.assertIn("quantity 12 → 5", output.getvalue())
            path = Path(tmp) / "report.html"
            write_report(db, second, path)
            soup = BeautifulSoup(path.read_text(), "html.parser")
            self.assertEqual(soup.select_one("summary strong").text, book.title)
            self.assertEqual(len(soup.select("tbody tr")), 2)
            self.assertEqual(soup.select_one("details")["data-category"], "Travel")
            self.assertNotIn("£8.99", soup.get_text())
            self.assertIn("—", soup.select("tbody tr")[1].text)
