from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import openpyxl

from quote_assistant.domain.models import (
    ProductCatalog,
    ProductSubject,
    WorkbookCell,
    WorkbookSummary,
)

SPREADSHEET_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


class ExcelParser:
    def parse_summary(self, path: Path, max_rows: int = 80, max_cols: int = 30) -> WorkbookSummary:
        workbook_values = openpyxl.load_workbook(path, data_only=True, read_only=True)
        workbook_formulas = openpyxl.load_workbook(path, data_only=False, read_only=True)
        text_parts: list[str] = []
        key_cells: list[WorkbookCell] = []
        amounts: list[float] = []

        for sheet_name in workbook_values.sheetnames:
            ws_values = workbook_values[sheet_name]
            ws_formulas = workbook_formulas[sheet_name]
            text_parts.append(f"Sheet: {sheet_name}")
            for row in range(1, min(ws_values.max_row, max_rows) + 1):
                row_values: list[str] = []
                for col in range(1, min(ws_values.max_column, max_cols) + 1):
                    value = ws_values.cell(row, col).value
                    formula_value = ws_formulas.cell(row, col).value
                    text = _cell_text(value)
                    if text:
                        row_values.append(text)
                        if self._is_key_cell_text(text):
                            key_cells.append(
                                WorkbookCell(
                                    sheet_name=sheet_name,
                                    coordinate=ws_values.cell(row, col).coordinate,
                                    value=value,
                                    formula=str(formula_value)
                                    if isinstance(formula_value, str)
                                    and formula_value.startswith("=")
                                    else None,
                                )
                            )
                        if self._looks_like_amount_label(row_values):
                            amount = self._find_numeric_in_row(ws_values, row, col + 1, max_cols)
                            if amount is not None:
                                amounts.append(amount)
                if row_values:
                    text_parts.append(" | ".join(row_values))

        return WorkbookSummary(
            path=str(path),
            filename=path.name,
            sheets=workbook_values.sheetnames,
            text="\n".join(text_parts),
            amount_candidates=amounts,
            key_cells=key_cells,
        )

    @staticmethod
    def _is_key_cell_text(text: str) -> bool:
        keywords = [
            "项目名称",
            "项目周期",
            "开始日期",
            "结束日期",
            "报价日期",
            "税率",
            "含税总金额",
            "含税总价",
            "未税总金额",
            "总价/元",
            "甲方",
            "乙方",
        ]
        return any(keyword in text for keyword in keywords)

    @staticmethod
    def _looks_like_amount_label(values: list[str]) -> bool:
        joined = "".join(values)
        return any(label in joined for label in ["含税总金额", "含税总价", "总价/元", "含税总价/元"])

    @staticmethod
    def _find_numeric_in_row(ws, row: int, start_col: int, max_cols: int) -> float | None:
        for col in range(start_col, min(ws.max_column, max_cols) + 1):
            value = ws.cell(row, col).value
            if isinstance(value, int | float):
                return float(value)
            if isinstance(value, str):
                cleaned = value.replace(",", "").replace("￥", "").strip()
                try:
                    return float(cleaned)
                except ValueError:
                    continue
        return None


class SubjectTemplateLoader:
    def load_directory(self, directory: Path) -> list[ProductCatalog]:
        catalogs: list[ProductCatalog] = []
        for path in sorted(directory.glob("*.xlsx")):
            rows = read_first_sheet_inline_rows(path)
            if len(rows) < 2:
                continue
            subjects: list[ProductSubject] = []
            for row in rows[1:]:
                if not row.get("A") or not row.get("C"):
                    continue
                subjects.append(
                    ProductSubject(
                        name=row.get("A", ""),
                        code=row.get("B", ""),
                        product_id=row.get("C", ""),
                        parent_id=row.get("D", ""),
                        subject_id=row.get("E", ""),
                    )
                )
            if not subjects:
                continue
            product_name = path.stem.replace("-产品科目模板", "").rstrip("-_ ")
            catalogs.append(
                ProductCatalog(
                    product_name=product_name,
                    product_id=subjects[0].product_id,
                    subjects=subjects,
                )
            )
        return catalogs


def read_first_sheet_inline_rows(path: Path) -> list[dict[str, str]]:
    """Read raw inline string cells even when workbook dimension metadata is wrong."""
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml")

    root = ET.fromstring(xml)
    rows: list[dict[str, str]] = []
    for row in root.findall(".//m:sheetData/m:row", SPREADSHEET_NS):
        values: dict[str, str] = {}
        for cell in row.findall("m:c", SPREADSHEET_NS):
            coordinate = cell.attrib.get("r", "")
            column = "".join(ch for ch in coordinate if ch.isalpha())
            text = ""
            inline = cell.find("m:is", SPREADSHEET_NS)
            if inline is not None:
                text = "".join(node.text or "" for node in inline.findall(".//m:t", SPREADSHEET_NS))
            value = cell.find("m:v", SPREADSHEET_NS)
            if value is not None:
                text = value.text or ""
            if column:
                values[column] = text
        if values:
            rows.append(values)
    return rows
