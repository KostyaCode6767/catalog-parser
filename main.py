import argparse
import logging
import os
import sys

from dotenv import load_dotenv

from src.exporter import export_to_csv, export_to_excel
from src.history import DEFAULT_HISTORY_PATH, compare_and_update_history
from src.notifier import send_telegram_report
from src.parser import DEFAULT_BASE_URL, BookParser, ParserError


def parse_args() -> argparse.Namespace:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Парсер каталога books.toscrape.com с выгрузкой в Excel."
    )
    parser.add_argument(
        "-p",
        "--pages",
        type=int,
        default=int(os.getenv("PAGES", "3")),
        help="Количество страниц для обхода (по умолчанию: 3)",
    )
    parser.add_argument(
        "-d",
        "--delay",
        type=float,
        default=float(os.getenv("DELAY", "1.0")),
        help="Пауза между запросами в секундах (по умолчанию: 1.0)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=os.getenv("OUTPUT_PATH", "data/result.xlsx"),
        help="Путь к итоговому Excel-файлу (по умолчанию: data/result.xlsx)",
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("BASE_URL", DEFAULT_BASE_URL),
        help=f"Базовый URL сайта (по умолчанию: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.getenv("TIMEOUT", "10.0")),
        help="Таймаут HTTP-запроса в секундах (по умолчанию: 10.0)",
    )
    parser.add_argument(
        "--start-url",
        default=os.getenv("START_URL"),
        help="URL страницы, с которой начать обход (по умолчанию: главная страница сайта)",
    )
    parser.add_argument(
        "--csv",
        nargs="?",
        const="data/result.csv",
        default=os.getenv("CSV_PATH"),
        help="Дополнительно сохранить результат в CSV (по умолчанию: data/result.csv)",
    )
    parser.add_argument(
        "--history",
        default=os.getenv("HISTORY_PATH", DEFAULT_HISTORY_PATH),
        help="Путь к файлу истории запусков (по умолчанию: data/history.json)",
    )
    parser.add_argument(
        "--no-telegram",
        action="store_true",
        help="Не отправлять уведомление в Telegram даже если заданы токены",
    )
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    logger = logging.getLogger(__name__)
    args = parse_args()

    parser = BookParser(
        base_url=args.base_url,
        delay=args.delay,
        timeout=args.timeout,
    )

    try:
        books = parser.parse(max_pages=args.pages, start_url=args.start_url)
        if not books:
            logger.error("Товары не найдены. Проверьте доступность сайта и разметку.")
            return 1

        source_key = args.start_url or parser.default_start_url
        enriched_books, changes, stats = compare_and_update_history(
            books, source_key=source_key, history_path=args.history
        )
        logger.info(
            "Сравнение с прошлым запуском: новых %d, рост цен %d, снижение %d, исчезло %d",
            stats["new_count"],
            stats["price_up_count"],
            stats["price_down_count"],
            stats["disappeared_count"],
        )

        output_path = export_to_excel(
            enriched_books, args.output, changes=changes, stats=stats
        )
        logger.info("Готово! Сохранено %d товаров в %s", len(enriched_books), output_path)
        if args.csv:
            csv_path = export_to_csv(enriched_books, args.csv)
            logger.info("Копия в CSV сохранена в %s", csv_path)

        if not args.no_telegram:
            send_telegram_report(stats, changes, output_path)
        return 0
    except (ParserError, ValueError, OSError) as exc:
        logger.error("Ошибка: %s", exc)
        return 1
    except KeyboardInterrupt:
        logger.warning("Выполнение прервано пользователем")
        return 130


if __name__ == "__main__":
    sys.exit(main())
