import json
import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_HISTORY_PATH = "data/history.json"


def parse_price(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
        return round(value, 2) if math.isfinite(value) else None

    text = re.sub(r"[^\d,.\-]", "", str(raw))
    if not text:
        return None
    if "," in text and "." in text:
        text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")

    try:
        value = float(text)
        return round(value, 2) if math.isfinite(value) else None
    except ValueError:
        return None


def is_in_stock(availability: str) -> bool:
    normalized = availability.strip().lower()
    return "in stock" in normalized or "в наличии" in normalized


def load_history(history_path: str | Path = DEFAULT_HISTORY_PATH) -> dict[str, Any]:
    path = Path(history_path)
    if not path.exists():
        return {"version": 1, "sources": {}}

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if isinstance(data, dict) and isinstance(data.get("sources"), dict):
            return data
        logger.warning("Неизвестный формат %s — история будет создана заново", path)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Не удалось прочитать историю %s: %s", path, exc)

    return {"version": 1, "sources": {}}


def compare_and_update_history(
    books: list[dict[str, Any]],
    source_key: str,
    history_path: str | Path = DEFAULT_HISTORY_PATH,
    save: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    history = load_history(history_path)
    source_snapshot = history["sources"].get(source_key, {})
    prev_items: dict[str, Any] = source_snapshot.get("items", {})
    is_first_run = not bool(source_snapshot)

    enriched_books: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    current_links: set[str] = set()

    for book in books:
        link = book["link"]
        current_links.add(link)
        curr_price = parse_price(book["price"])
        curr_in_stock = is_in_stock(book["availability"])
        prev = prev_items.get(link)

        enriched = dict(book)
        enriched["price_value"] = curr_price
        enriched["prev_price"] = None
        enriched["price_diff"] = None
        enriched["price_change_pct"] = None
        reasons: list[str] = []

        if prev is None:
            if not is_first_run:
                reasons.append("Новый товар")
        else:
            prev_price = parse_price(prev.get("price"))
            enriched["prev_price"] = prev_price

            if (
                prev_price is not None
                and curr_price is not None
                and curr_price != prev_price
            ):
                diff = round(curr_price - prev_price, 2)
                enriched["price_diff"] = diff
                if prev_price > 0:
                    enriched["price_change_pct"] = round(diff / prev_price * 100, 2)
                reasons.append("Цена снизилась" if diff < 0 else "Цена выросла")

            prev_in_stock = bool(prev.get("in_stock", is_in_stock(prev.get("availability", ""))))
            if prev_in_stock != curr_in_stock:
                reasons.append("Появился в наличии" if curr_in_stock else "Закончился")

        enriched["status_change"] = "; ".join(reasons) if reasons else "Без изменений"
        enriched_books.append(enriched)

        if reasons:
            changes.append(enriched)

    disappeared_count = 0
    if not is_first_run:
        for link, prev in prev_items.items():
            if link in current_links:
                continue
            disappeared_count += 1
            changes.append(
                {
                    "title": prev.get("title", ""),
                    "price": prev.get("price"),
                    "price_value": parse_price(prev.get("price")),
                    "availability": "Не найден в текущей выгрузке",
                    "link": link,
                    "prev_price": parse_price(prev.get("price")),
                    "price_diff": None,
                    "price_change_pct": None,
                    "status_change": "Исчез из выгрузки",
                }
            )

    prices = [b["price_value"] for b in enriched_books if b["price_value"] is not None]
    in_stock_count = sum(1 for b in enriched_books if is_in_stock(b["availability"]))
    total = len(enriched_books)

    stats = {
        "is_first_run": is_first_run,
        "total": total,
        "in_stock": in_stock_count,
        "out_of_stock": total - in_stock_count,
        "out_of_stock_share": round((total - in_stock_count) / total * 100, 2) if total else 0.0,
        "avg_price": round(sum(prices) / len(prices), 2) if prices else None,
        "min_price": min(prices) if prices else None,
        "max_price": max(prices) if prices else None,
        "new_count": sum(1 for b in changes if b["status_change"] == "Новый товар"),
        "price_up_count": sum(1 for b in enriched_books if (b["price_diff"] or 0) > 0),
        "price_down_count": sum(1 for b in enriched_books if (b["price_diff"] or 0) < 0),
        "stock_changed_count": sum(
            1
            for b in enriched_books
            if "наличии" in b["status_change"] or "Закончился" in b["status_change"]
        ),
        "disappeared_count": disappeared_count,
        "total_changes": len(changes),
    }

    if save:
        history["sources"][source_key] = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "items": {
                b["link"]: {
                    "title": b["title"],
                    "price": b["price_value"],
                    "availability": b["availability"],
                    "in_stock": is_in_stock(b["availability"]),
                }
                for b in enriched_books
            },
        }
        path = Path(history_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(history, file, ensure_ascii=False, indent=2)
        logger.info("История запусков сохранена в %s", path)

    return enriched_books, changes, stats
