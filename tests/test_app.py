import unittest

from app import prepare_table


class TestAppTableFormatting(unittest.TestCase):
    def test_prepare_table_formats_currency_and_replaces_none(self) -> None:
        rows = [
            {
                "title": "Book A",
                "price": "£51.77",
                "prev_price": None,
                "price_diff": None,
                "price_change_pct": None,
                "availability": "In stock",
                "status_change": "Без изменений",
                "link": "https://books.toscrape.com/catalogue/book-a_1/index.html",
            },
            {
                "title": "Book B",
                "price": "£8.00",
                "prev_price": 10.0,
                "price_diff": -2.0,
                "price_change_pct": -20.0,
                "availability": "Out of stock",
                "status_change": "Цена снизилась; Закончился",
                "link": "https://books.toscrape.com/catalogue/book-b_2/index.html",
            },
        ]

        df = prepare_table(rows)

        self.assertEqual(df.loc[0, "price"], "£51.77")
        self.assertEqual(df.loc[0, "prev_price"], "—")
        self.assertEqual(df.loc[0, "price_diff"], "—")
        self.assertEqual(df.loc[0, "price_change_pct"], "—")
        self.assertEqual(df.loc[1, "prev_price"], "£10.00")
        self.assertEqual(df.loc[1, "price_diff"], "-£2.00")
        self.assertEqual(df.loc[1, "price_change_pct"], "-20.00%")


if __name__ == "__main__":
    unittest.main()
