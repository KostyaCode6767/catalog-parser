import base64
import logging
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from src.exporter import COLUMNS, export_to_csv, export_to_excel
from src.history import DEFAULT_HISTORY_PATH, compare_and_update_history, parse_price
from src.notifier import send_telegram_report
from src.parser import BookParser, ParserError

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_URL = "https://books.toscrape.com/catalogue/page-1.html"
OUTPUT_XLSX = BASE_DIR / "data" / "result.xlsx"
OUTPUT_CSV = BASE_DIR / "data" / "result.csv"
DEMO_XLSX = BASE_DIR / "examples" / "sample_output.xlsx"
BG_ART_PATH = BASE_DIR / "assets" / "bg_art.webp"

TEXT_COLUMNS = ["title", "availability", "status_change"]

load_dotenv(BASE_DIR / ".env")


class ListLogHandler(logging.Handler):
    def __init__(self, buffer: list[str]) -> None:
        super().__init__()
        self.buffer = buffer

    def emit(self, record: logging.LogRecord) -> None:
        self.buffer.append(self.format(record))


@st.cache_data
def load_background_data_uri() -> str:
    if not BG_ART_PATH.exists():
        return ""
    encoded = base64.b64encode(BG_ART_PATH.read_bytes()).decode("ascii")
    return f"data:image/webp;base64,{encoded}"


def inject_layout_styles() -> None:
    bg_uri = load_background_data_uri()
    app_background = (
        f"""
        .stApp {{
            background-color: #08080A;
            background-image: linear-gradient(rgba(8, 8, 10, 0.10), rgba(8, 8, 10, 0.28)), url("{bg_uri}");
            background-size: cover;
            background-position: center top;
            background-attachment: fixed;
        }}
        [data-testid="stExpander"],
        [data-testid="stDataFrame"],
        [data-testid="stStatusWidget"] {{
            background-color: #141416;
        }}
        """
        if bg_uri
        else ""
    )
    st.markdown(
        f"""
        <style>
        .block-container {{
            max-width: 1050px;
            padding-top: 2.5rem;
            padding-bottom: 3rem;
        }}
        .eyebrow {{
            color: #F97316;
            font-size: 0.75rem;
            font-weight: 600;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            margin-bottom: 0.25rem;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has([data-testid="stMetric"]) {{
            background-color: #111113;
            border: 1px solid #27272A;
            border-radius: 12px;
            padding: 0.35rem 0.5rem;
        }}
        {app_background}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _format_money(value, signed: bool = False) -> str:
    number = parse_price(value)
    if number is None:
        return "—"
    if signed and number != 0:
        return f"{'+' if number > 0 else '-'}£{abs(number):.2f}"
    return f"£{number:.2f}"


def _format_pct(value) -> str:
    if value is None or pd.isna(value):
        return "—"
    number = float(value)
    sign = "+" if number > 0 else ""
    return f"{sign}{number:.2f}%"


def prepare_table(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    df = df[[c for c in COLUMNS if c in df.columns]].copy()

    if "price" in df.columns:
        df["price"] = df["price"].map(_format_money)
    if "prev_price" in df.columns:
        df["prev_price"] = df["prev_price"].map(_format_money)
    if "price_diff" in df.columns:
        df["price_diff"] = df["price_diff"].map(lambda v: _format_money(v, signed=True))
    if "price_change_pct" in df.columns:
        df["price_change_pct"] = df["price_change_pct"].map(_format_pct)

    for col in TEXT_COLUMNS:
        if col in df.columns:
            df[col] = df[col].fillna("—").replace("", "—")

    return df


def get_column_config() -> dict:
    return {
        "title": st.column_config.TextColumn("Название", width="large"),
        "price": st.column_config.TextColumn("Цена", width="small"),
        "prev_price": st.column_config.TextColumn("Пред. цена", width="small"),
        "price_diff": st.column_config.TextColumn("Изм. цены", width="small"),
        "price_change_pct": st.column_config.TextColumn("Изм. %", width="small"),
        "availability": st.column_config.TextColumn("Наличие"),
        "status_change": st.column_config.TextColumn("Статус"),
        "link": st.column_config.LinkColumn("Ссылка", display_text="Открыть", width="small"),
    }


def run_pipeline(url: str, pages: int, delay: float, notify: bool) -> None:
    logs: list[str] = []
    handler = ListLogHandler(logs)
    handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s", datefmt="%H:%M:%S"))
    root_logger = logging.getLogger()
    previous_level = root_logger.level
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(handler)

    try:
        with st.status("Проверяю каталог...", expanded=True) as status:
            st.write("Загружаю страницы каталога")
            parser = BookParser(base_url=url, delay=delay)
            books = parser.parse(max_pages=pages, start_url=url)
            if not books:
                raise ValueError("Товары не найдены. Проверьте ссылку и доступность сайта.")

            st.write(f"Собрано {len(books)} товаров. Сравниваю с предыдущим запуском")
            enriched_books, changes, stats = compare_and_update_history(
                books, source_key=url, history_path=BASE_DIR / DEFAULT_HISTORY_PATH
            )

            st.write("Формирую Excel-отчёт")
            export_to_excel(enriched_books, OUTPUT_XLSX, changes=changes, stats=stats)
            export_to_csv(enriched_books, OUTPUT_CSV)

            if notify:
                send_telegram_report(stats, changes, OUTPUT_XLSX)

            st.session_state["result"] = {
                "books": enriched_books,
                "changes": changes,
                "stats": stats,
                "excel_bytes": OUTPUT_XLSX.read_bytes(),
                "csv_bytes": OUTPUT_CSV.read_bytes(),
                "logs": logs,
                "url": url,
            }
            status.update(label=f"Готово: собрано {len(enriched_books)} товаров", state="complete")
    except PermissionError:
        st.error(
            "Файл Excel-отчёта сейчас открыт в Excel. "
            "Закройте его и нажмите «Проверить цены» ещё раз."
        )
    except (ParserError, ValueError, OSError) as exc:
        st.error(f"Не удалось выполнить сбор: {exc}")
    finally:
        root_logger.removeHandler(handler)
        root_logger.setLevel(previous_level)
        if logs:
            st.session_state["last_logs"] = logs


def render_results() -> None:
    result = st.session_state.get("result")
    if not result:
        logs = st.session_state.get("last_logs")
        if logs:
            with st.expander("Журнал выполнения"):
                st.code("\n".join(logs), language=None)
        return

    stats = result["stats"]
    is_first_run = stats["is_first_run"]
    changes_count = 0 if is_first_run else stats["total_changes"]
    avg_price = f"£{stats['avg_price']:.2f}" if stats["avg_price"] is not None else "—"

    st.divider()

    col_total, col_avg, col_changes = st.columns(3, gap="medium")
    with col_total.container(border=True):
        st.metric("Товаров", stats["total"])
    with col_avg.container(border=True):
        st.metric("Средняя цена", avg_price)
    with col_changes.container(border=True):
        st.metric("Изменений с прошлого запуска", changes_count)

    st.write("")
    action_col, _ = st.columns([1, 2])
    with action_col:
        st.download_button(
            "Скачать Excel-отчёт",
            data=result["excel_bytes"],
            file_name="result.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
        )

    column_config = get_column_config()
    items_df = prepare_table(result["books"])

    if is_first_run:
        (tab_items,) = st.tabs(["Товары"])
        with tab_items:
            st.dataframe(
                items_df,
                column_config=column_config,
                use_container_width=True,
                hide_index=True,
            )
        st.info("Это первый запуск. Динамика цен появится после следующего сбора.")
    else:
        tab_items, tab_changes = st.tabs(["Товары", "Изменения с прошлого запуска"])
        with tab_items:
            st.dataframe(
                items_df,
                column_config=column_config,
                use_container_width=True,
                hide_index=True,
            )
        with tab_changes:
            changes = result["changes"]
            if not changes:
                st.write("С прошлого запуска цены и наличие не изменились.")
            else:
                st.caption(
                    f"Новых: {stats['new_count']} · "
                    f"Подорожало: {stats['price_up_count']} · "
                    f"Подешевело: {stats['price_down_count']} · "
                    f"Исчезло: {stats['disappeared_count']}"
                )
                st.dataframe(
                    prepare_table(changes),
                    column_config=column_config,
                    use_container_width=True,
                    hide_index=True,
                )

    logs = result.get("logs") or st.session_state.get("last_logs")
    if logs:
        with st.expander("Журнал выполнения"):
            st.code("\n".join(logs), language=None)


def main() -> None:
    st.set_page_config(page_title="Мониторинг каталога и цен", layout="centered")
    inject_layout_styles()

    st.markdown(
        '<div class="eyebrow">Catalog &amp; Price Monitoring</div>',
        unsafe_allow_html=True,
    )
    st.title("Мониторинг цен конкурентов")
    st.write(
        "Собирает товары и цены с каталога, показывает изменения с прошлого запуска "
        "и отдаёт готовый Excel."
    )

    url_col, button_col = st.columns([4, 1], vertical_alignment="bottom")
    with url_col:
        url = st.text_input("URL каталога", value=DEFAULT_URL)
    with button_col:
        start = st.button("Проверить цены", type="primary", use_container_width=True)

    with st.expander("Дополнительно"):
        opt_col1, opt_col2 = st.columns(2)
        with opt_col1:
            pages = st.number_input("Количество страниц", min_value=1, max_value=50, value=1, step=1)
        with opt_col2:
            delay = st.slider(
                "Пауза между запросами (сек)", min_value=0.0, max_value=5.0, value=1.0, step=0.5
            )

        telegram_configured = bool(
            os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")
        )
        if telegram_configured:
            notify = st.toggle("Отправить отчёт в Telegram", value=True)
        else:
            notify = False
            st.caption("Telegram не настроен")

        if DEMO_XLSX.exists():
            st.download_button(
                "Скачать демо-отчёт",
                data=DEMO_XLSX.read_bytes(),
                file_name="sample_output.xlsx",
                type="secondary",
            )

    if start:
        cleaned_url = url.strip()
        if not cleaned_url.startswith(("http://", "https://")):
            st.error("Введите корректную ссылку на каталог (начинается с http:// или https://).")
        else:
            run_pipeline(cleaned_url, int(pages), float(delay), bool(notify))

    render_results()


if __name__ == "__main__":
    main()
