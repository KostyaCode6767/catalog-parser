from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.history import is_in_stock, parse_price

COLUMNS = [
    "title",
    "price",
    "prev_price",
    "price_diff",
    "price_change_pct",
    "availability",
    "status_change",
    "link",
]

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF")
ACCENT_FILL = PatternFill("solid", fgColor="D9E1F2")
UP_FILL = PatternFill("solid", fgColor="FCE4D6")
UP_FONT = Font(color="C00000", bold=True)
DOWN_FILL = PatternFill("solid", fgColor="E2EFDA")
DOWN_FONT = Font(color="375623", bold=True)
LINK_FONT = Font(color="0563C1", underline="single")
THIN_BORDER = Border(
    bottom=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
)

PRICE_FORMAT = '"£"#,##0.00'
DIFF_FORMAT = '+"£"#,##0.00;-"£"#,##0.00;"£"0.00'
PCT_FORMAT = '+0.00"%";-0.00"%";0.00"%"'


def _normalize_row(book: dict[str, Any]) -> dict[str, Any]:
    price_value = book.get("price_value")
    if price_value is None:
        price_value = parse_price(book.get("price"))

    return {
        "title": book.get("title", ""),
        "price": price_value,
        "prev_price": book.get("prev_price"),
        "price_diff": book.get("price_diff"),
        "price_change_pct": book.get("price_change_pct"),
        "availability": book.get("availability", ""),
        "status_change": book.get("status_change", ""),
        "link": book.get("link", ""),
    }


def _compute_stats(books: list[dict[str, Any]]) -> dict[str, Any]:
    prices = [
        p
        for p in (b.get("price_value") or parse_price(b.get("price")) for b in books)
        if p is not None
    ]
    total = len(books)
    in_stock = sum(1 for b in books if is_in_stock(b.get("availability", "")))
    changed = [b for b in books if b.get("status_change") not in (None, "", "Без изменений")]
    return {
        "total": total,
        "in_stock": in_stock,
        "out_of_stock": total - in_stock,
        "out_of_stock_share": round((total - in_stock) / total * 100, 2) if total else 0.0,
        "avg_price": round(sum(prices) / len(prices), 2) if prices else None,
        "min_price": min(prices) if prices else None,
        "max_price": max(prices) if prices else None,
        "new_count": sum(1 for b in changed if b.get("status_change") == "Новый товар"),
        "price_up_count": sum(1 for b in books if (b.get("price_diff") or 0) > 0),
        "price_down_count": sum(1 for b in books if (b.get("price_diff") or 0) < 0),
        "stock_changed_count": sum(
            1 for b in books if "наличии" in b.get("status_change", "") or "Закончился" in b.get("status_change", "")
        ),
        "disappeared_count": 0,
        "total_changes": len(changed),
    }


def _style_dataframe_sheet(worksheet, df: pd.DataFrame) -> None:
    worksheet.freeze_panes = "A2"
    if len(df) > 0:
        worksheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{len(df) + 1}"

    for cell in worksheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    worksheet.row_dimensions[1].height = 28

    col_idx = {name: idx for idx, name in enumerate(COLUMNS, start=1)}
    diff_col_letter = get_column_letter(col_idx["price_diff"])

    for row_idx in range(2, len(df) + 2):
        for cell in worksheet[row_idx]:
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="center")

        for price_col in ("price", "prev_price"):
            cell = worksheet.cell(row=row_idx, column=col_idx[price_col])
            if isinstance(cell.value, (int, float)):
                cell.number_format = PRICE_FORMAT

        diff_cell = worksheet.cell(row=row_idx, column=col_idx["price_diff"])
        if isinstance(diff_cell.value, (int, float)):
            diff_cell.number_format = DIFF_FORMAT

        pct_cell = worksheet.cell(row=row_idx, column=col_idx["price_change_pct"])
        if isinstance(pct_cell.value, (int, float)):
            pct_cell.number_format = PCT_FORMAT

        status_cell = worksheet.cell(row=row_idx, column=col_idx["status_change"])
        if status_cell.value and status_cell.value != "Без изменений":
            status_cell.fill = ACCENT_FILL
            status_cell.font = Font(bold=True, color="1F4E78")

        link_cell = worksheet.cell(row=row_idx, column=col_idx["link"])
        if link_cell.value:
            link_cell.hyperlink = str(link_cell.value)
            link_cell.font = LINK_FONT

    if len(df) > 0:
        diff_range = f"{diff_col_letter}2:{diff_col_letter}{len(df) + 1}"
        worksheet.conditional_formatting.add(
            diff_range,
            CellIsRule(operator="greaterThan", formula=["0"], fill=UP_FILL, font=UP_FONT),
        )
        worksheet.conditional_formatting.add(
            diff_range,
            CellIsRule(operator="lessThan", formula=["0"], fill=DOWN_FILL, font=DOWN_FONT),
        )

    for col_idx_num, column in enumerate(COLUMNS, start=1):
        values = df[column].tolist() if column in df else []
        max_length = max(
            [len(str(column)), *(len(str(v)) for v in values if v is not None and not pd.isna(v))],
            default=12,
        )
        width = min(max(max_length + 3, 12), 70)
        worksheet.column_dimensions[get_column_letter(col_idx_num)].width = width


def _write_summary_sheet(writer: pd.ExcelWriter, stats: dict[str, Any], changes_count: int) -> None:
    worksheet = writer.book.create_sheet("Сводка", 0)
    worksheet["A1"] = "Отчёт мониторинга каталога и цен"
    worksheet["A1"].font = Font(bold=True, size=15, color="1F4E78")
    worksheet["A2"] = f"Сформирован: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"
    worksheet["A2"].font = Font(italic=True, color="666666")

    rows = [
        ("Показатель", "Значение"),
        ("Всего товаров", stats["total"]),
        ("В наличии", stats["in_stock"]),
        ("Нет в наличии", stats["out_of_stock"]),
        ("Доля отсутствующих, %", stats["out_of_stock_share"] / 100),
        ("Средняя цена", stats["avg_price"]),
        ("Минимальная цена", stats["min_price"]),
        ("Максимальная цена", stats["max_price"]),
        ("Новых товаров", stats["new_count"]),
        ("Цена выросла", stats["price_up_count"]),
        ("Цена снизилась", stats["price_down_count"]),
        ("Изменения наличия", stats["stock_changed_count"]),
        ("Исчезло из выгрузки", stats.get("disappeared_count", 0)),
        ("Всего изменений (лист «Изменения»)", changes_count),
    ]

    start_row = 4
    for row_offset, (label, value) in enumerate(rows):
        row_idx = start_row + row_offset
        label_cell = worksheet.cell(row=row_idx, column=1, value=label)
        value_cell = worksheet.cell(row=row_idx, column=2, value=value)
        label_cell.border = THIN_BORDER
        value_cell.border = THIN_BORDER

        if row_offset == 0:
            label_cell.fill = HEADER_FILL
            label_cell.font = HEADER_FONT
            value_cell.fill = HEADER_FILL
            value_cell.font = HEADER_FONT
        elif label in ("Средняя цена", "Минимальная цена", "Максимальная цена"):
            value_cell.number_format = PRICE_FORMAT
            value_cell.font = Font(bold=True)
        elif label == "Доля отсутствующих, %":
            value_cell.number_format = "0.00%"
            value_cell.font = Font(bold=True)
        else:
            value_cell.font = Font(bold=True)
            if row_offset % 2 == 0:
                label_cell.fill = ACCENT_FILL
                value_cell.fill = ACCENT_FILL

    worksheet.column_dimensions["A"].width = 38
    worksheet.column_dimensions["B"].width = 22
    worksheet.views.sheetView[0].showGridLines = True


def export_to_excel(
    books: list[dict[str, Any]],
    output_path: str | Path,
    changes: list[dict[str, Any]] | None = None,
    stats: dict[str, Any] | None = None,
) -> Path:
    if not books:
        raise ValueError("Нет данных для экспорта: список товаров пуст")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if stats is None:
        stats = _compute_stats(books)
    if changes is None:
        changes = [
            b for b in books if b.get("status_change") not in (None, "", "Без изменений")
        ]

    df = pd.DataFrame([_normalize_row(b) for b in books], columns=COLUMNS)
    changes_df = pd.DataFrame([_normalize_row(b) for b in changes], columns=COLUMNS)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Товары")
        _style_dataframe_sheet(writer.sheets["Товары"], df)

        changes_df.to_excel(writer, index=False, sheet_name="Изменения")
        changes_sheet = writer.sheets["Изменения"]
        _style_dataframe_sheet(changes_sheet, changes_df)
        if changes_df.empty:
            note = changes_sheet.cell(
                row=3,
                column=1,
                value="Изменений с прошлого запуска нет (первый запуск или цены и наличие стабильны).",
            )
            note.font = Font(italic=True, color="666666")

        _write_summary_sheet(writer, stats, len(changes_df))

    return path


def export_to_csv(books: list[dict[str, Any]], output_path: str | Path) -> Path:
    if not books:
        raise ValueError("Нет данных для экспорта: список товаров пуст")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame([_normalize_row(b) for b in books], columns=COLUMNS)
    df.to_csv(path, index=False, encoding="utf-8-sig")

    return path
