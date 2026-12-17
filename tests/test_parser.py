import unittest
from unittest.mock import MagicMock, patch

from bs4 import BeautifulSoup

from src.parser import BookParser

PAGE_1_HTML = """
<html><body>
  <article class="product_pod">
    <h3><a href="catalogue/book-one_1/index.html" title="Book One: A Long Title">Book One...</a></h3>
    <p class="price_color">£12.50</p>
    <p class="instock availability">  In stock  </p>
  </article>
  <li class="next"><a href="catalogue/page-2.html">next</a></li>
</body></html>
"""

PAGE_2_HTML = """
<html><body>
  <article class="product_pod">
    <h3><a href="book-two_2/index.html" title="Book Two">Book Two</a></h3>
    <p class="price_color">£25.00</p>
    <p class="instock availability">In stock</p>
  </article>
</body></html>
"""


class TestBookParser(unittest.TestCase):
    def test_parse_books_extracts_fields_and_absolute_links(self) -> None:
        books = BookParser.parse_books(
            PAGE_1_HTML, "https://books.toscrape.com/index.html"
        )

        self.assertEqual(len(books), 1)
        self.assertEqual(
            books[0],
            {
                "title": "Book One: A Long Title",
                "price": "£12.50",
                "availability": "In stock",
                "link": "https://books.toscrape.com/catalogue/book-one_1/index.html",
            },
        )

    @patch("src.parser.time.sleep")
    def test_parse_traverses_pages_with_delay(self, mock_sleep: MagicMock) -> None:
        parser = BookParser(delay=1.5)
        parser._fetch = MagicMock(  # type: ignore[method-assign]
            side_effect=[
                BeautifulSoup(PAGE_1_HTML, "html.parser"),
                BeautifulSoup(PAGE_2_HTML, "html.parser"),
            ]
        )

        books = parser.parse(max_pages=5)

        self.assertEqual(len(books), 2)
        self.assertEqual(
            books[1]["link"],
            "https://books.toscrape.com/catalogue/book-two_2/index.html",
        )
        self.assertEqual(parser._fetch.call_count, 2)
        mock_sleep.assert_called_once_with(1.5)

    @patch("src.parser.time.sleep")
    def test_parse_starts_from_custom_start_url(self, mock_sleep: MagicMock) -> None:
        parser = BookParser(base_url="https://books.toscrape.com", delay=0)
        parser._fetch = MagicMock(  # type: ignore[method-assign]
            return_value=BeautifulSoup(PAGE_2_HTML, "html.parser")
        )
        start_url = "https://books.toscrape.com/catalogue/page-2.html"

        books = parser.parse(max_pages=1, start_url=start_url)

        parser._fetch.assert_called_once_with(start_url)
        self.assertEqual(len(books), 1)
        mock_sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
