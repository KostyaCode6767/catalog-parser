import logging
import os
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)

TELEGRAM_API_URL = "https://api.telegram.org/bot{token}/sendMessage"


def format_telegram_message(
    stats: dict[str, Any],
    changes: list[dict[str, Any]],
    output_path: str | Path,
) -> str:
    lines = [
        "Отчёт мониторинга каталога",
        f"Собрано товаров: {stats['total']} (в наличии: {stats['in_stock']})",
        (
            f"Изменений цен: {stats['price_up_count'] + stats['price_down_count']} "
            f"(рост: {stats['price_up_count']}, снижение: {stats['price_down_count']})"
        ),
        f"Новых товаров: {stats['new_count']}, исчезло: {stats['disappeared_count']}",
    ]

    priced_changes = [c for c in changes if c.get("price_change_pct") is not None]
    priced_changes.sort(key=lambda c: abs(c["price_change_pct"]), reverse=True)

    if priced_changes:
        lines.append("")
        lines.append("Топ-3 изменения цен:")
        for item in priced_changes[:3]:
            sign = "+" if item["price_diff"] > 0 else ""
            lines.append(
                f"• {item['title']}: {item['prev_price']:.2f} -> {item['price_value']:.2f} "
                f"({sign}{item['price_change_pct']:.2f}%)"
            )

    lines.append("")
    lines.append(f"Файл Excel: {Path(output_path).resolve()}")
    return "\n".join(lines)


def send_telegram_report(
    stats: dict[str, Any],
    changes: list[dict[str, Any]],
    output_path: str | Path,
    token: str | None = None,
    chat_id: str | None = None,
) -> bool:
    bot_token = token or os.getenv("TELEGRAM_BOT_TOKEN")
    target_chat = chat_id or os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not target_chat:
        logger.info(
            "Telegram-уведомление пропущено: TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID не заданы в .env"
        )
        return False

    text = format_telegram_message(stats, changes, output_path)
    try:
        response = requests.post(
            TELEGRAM_API_URL.format(token=bot_token),
            json={"chat_id": target_chat, "text": text},
            timeout=10,
        )
        response.raise_for_status()
        logger.info("Отчёт отправлен в Telegram")
        return True
    except requests.RequestException as exc:
        logger.warning("Не удалось отправить уведомление в Telegram: %s", exc)
        return False
