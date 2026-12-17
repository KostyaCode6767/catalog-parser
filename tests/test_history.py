import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

from src.exporter import export_to_excel
from src.history import compare_and_update_history
from src.notifier import send_telegram_report

URL_A = "https://books.toscrape.com/catalogue/book-a_1/index.html"
URL_B = "https://books.toscrape.com/catalogue/book-b_2/index.html"


def make_book(link: str, title: str, price: str, availability: str = "In stock") -> dict:
    return {"title": title, "price": price, "availability": availability, "link": link}


class TestHistoryAndReport(unittest.TestCase):
    def test_detects_price_drop_stock_change_and_disappeared(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            history_path = Path(tmp) / "history.json"
            source = "https://books.toscrape.com/catalogue/page-1.html"

            first_run = [
                make_book(URL_A, "Book A", "£10.00"),
                make_book(URL_B, "Book B", "£20.00"),
            ]
            enriched, changes, stats = compare_and_update_history(
                first_run, source, history_path
            )
            self.assertTrue(stats["is_first_run"])
            self.assertEqual(changes, [])
            self.assertEqual(enriched[0]["price_value"], 10.0)

            second_run = [
                make_book(URL_A, "Book A", "£8.00", "Out of stock"),
            ]
            enriched, changes, stats = compare_and_update_history(
                second_run, source, history_path
            )

            book_a = enriched[0]
            self.assertEqual(book_a["prev_price"], 10.0)
            self.assertEqual(book_a["price_diff"], -2.0)
            self.assertEqual(book_a["price_change_pct"], -20.0)
            self.assertIn("Цена снизилась", book_a["status_change"])
            self.assertIn("Закончился", book_a["status_change"])

            self.assertEqual(stats["price_down_count"], 1)
            self.assertEqual(stats["disappeared_count"], 1)
            self.assertEqual(len(changes), 2)

            excel_path = export_to_excel(
                enriched, Path(tmp) / "result.xlsx", changes=changes, stats=stats
            )
            wb = load_workbook(excel_path)
            self.assertEqual(wb.sheetnames, ["Сводка", "Товары", "Изменения"])
            self.assertEqual(wb["Товары"].freeze_panes, "A2")
            self.assertEqual(wb["Товары"]["B2"].value, 8.0)
            self.assertIsNotNone(wb["Товары"]["H2"].hyperlink)
            self.assertEqual(wb["Изменения"].max_row, 3)

    @patch("src.notifier.requests.post")
    def test_telegram_skipped_without_credentials(self, mock_post) -> None:
        stats = {"total": 1, "in_stock": 1, "price_up_count": 0, "price_down_count": 0, "new_count": 0, "disappeared_count": 0}
        with patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""}):
            sent = send_telegram_report(stats, [], "data/result.xlsx")

        self.assertFalse(sent)
        mock_post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
