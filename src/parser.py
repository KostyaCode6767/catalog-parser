import logging
import time
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://books.toscrape.com"
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


class ParserError(Exception):
    """Ошибка при загрузке или разборе страницы каталога."""


class BookParser:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        delay: float = 1.0,
        timeout: float = 10.0,
        max_retries: int = 3,
        session: requests.Session | None = None,
    ) -> None:
        if base_url.endswith(".html"):
            self.base_url = base_url
            self.default_start_url = base_url
        else:
            self.base_url = base_url.rstrip("/") + "/"
            self.default_start_url = urljoin(self.base_url, "index.html")
        self.delay = max(0.0, delay)
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.session = session or requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def _fetch(self, url: str) -> BeautifulSoup:
        last_error: requests.RequestException | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, timeout=self.timeout)
                response.raise_for_status()
                response.encoding = "utf-8"
                return BeautifulSoup(response.text, "html.parser")
            except requests.RequestException as exc:
                last_error = exc
                logger.warning(
                    "Ошибка запроса %s (попытка %d/%d): %s",
                    url,
                    attempt,
                    self.max_retries,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.delay * attempt)

        raise ParserError(f"Не удалось загрузить страницу {url}: {last_error}")

    @staticmethod
    def parse_books(html: str, page_url: str) -> list[dict[str, Any]]:
        soup = BeautifulSoup(html, "html.parser")
        books: list[dict[str, Any]] = []

        for card in soup.select("article.product_pod"):
            title_tag = card.select_one("h3 a")
            price_tag = card.select_one("p.price_color")
            availability_tag = card.select_one("p.instock.availability")

            if not (title_tag and price_tag and availability_tag):
                logger.debug("Пропущена карточка товара с неполной разметкой")
                continue

            href = title_tag.get("href", "")
            title = title_tag.get("title") or title_tag.get_text(strip=True)
            availability = " ".join(availability_tag.get_text().split())

            books.append(
                {
                    "title": title,
                    "price": price_tag.get_text(strip=True),
                    "availability": availability,
                    "link": urljoin(page_url, href),
                }
            )

        return books

    @staticmethod
    def get_next_page_url(html: str, current_url: str) -> str | None:
        soup = BeautifulSoup(html, "html.parser")
        next_link = soup.select_one("li.next a")
        if not next_link or not next_link.get("href"):
            return None
        return urljoin(current_url, next_link["href"])

    def parse(
        self, max_pages: int = 3, start_url: str | None = None
    ) -> list[dict[str, Any]]:
        if max_pages < 1:
            raise ValueError("max_pages должен быть не меньше 1")

        all_books: list[dict[str, Any]] = []
        current_url: str | None = start_url or self.default_start_url
        page_number = 1

        while current_url and page_number <= max_pages:
            logger.info("Загрузка страницы %d/%d: %s", page_number, max_pages, current_url)
            soup = self._fetch(current_url)
            html = str(soup)

            page_books = self.parse_books(html, current_url)
            if not page_books:
                logger.warning("На странице %s не найдено товаров", current_url)
                break

            all_books.extend(page_books)
            logger.info("Найдено товаров: %d (всего: %d)", len(page_books), len(all_books))

            current_url = self.get_next_page_url(html, current_url)
            page_number += 1

            if current_url and page_number <= max_pages and self.delay > 0:
                time.sleep(self.delay)

        return all_books
