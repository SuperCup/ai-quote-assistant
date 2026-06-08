from __future__ import annotations

import re
import uuid
from dataclasses import replace
from datetime import date
from pathlib import Path

import openpyxl

from quote_assistant.config import Settings
from quote_assistant.domain.models import (
    AmountReconciliation,
    EvidenceRef,
    EvidenceType,
    ProcessingRequest,
    ProductCatalog,
    QuoteDraft,
    QuoteLine,
)
from quote_assistant.extraction.llm_splitter import LlmQuoteLineSplitter
from quote_assistant.extraction.rules import RuleExtractor
from quote_assistant.ingestion.email_parser import EmailParser, new_processing_dir
from quote_assistant.ingestion.excel_parser import ExcelParser, SubjectTemplateLoader
from quote_assistant.llm.provider import build_llm_provider
from quote_assistant.security.desensitizer import Desensitizer
from quote_assistant.validation.quote_validator import QuoteDraftValidator

LINE_KEYWORDS = [
    "服务费",
    "配置",
    "核销",
    "促销",
    "广告",
    "资金占用",
    "垫资",
    "设计",
    "税",
    "运营",
]

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"}


class QuoteProcessingService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.email_parser = EmailParser()
        self.excel_parser = ExcelParser()
        self.subject_loader = SubjectTemplateLoader()
        self.rules = RuleExtractor()
        self.desensitizer = Desensitizer()
        self.llm_splitter = LlmQuoteLineSplitter(build_llm_provider(settings))
        self.validator = QuoteDraftValidator()

    def process(self, request: ProcessingRequest) -> list[QuoteDraft]:
        processing_dir = new_processing_dir(self.settings.local_data_dir)
        parsed_email = self.email_parser.parse_file(request.source_path, output_dir=processing_dir)
        catalogs = (
            self.subject_loader.load_directory(request.subject_template_dir)
            if request.subject_template_dir
            else []
        )
        source_text = parsed_email.all_email_text()
        workbook_paths = [
            Path(item.saved_path)
            for item in parsed_email.all_attachments()
            if item.saved_path and item.filename.lower().endswith(".xlsx")
        ]
        image_paths = [
            Path(item.saved_path)
            for item in parsed_email.all_attachments()
            if item.saved_path
            and (
                item.content_type.startswith("image/")
                or Path(item.filename).suffix.lower() in IMAGE_EXTENSIONS
            )
        ]
        workbook_summaries = [self.excel_parser.parse_summary(path) for path in workbook_paths]
        combined_text = "\n".join([source_text] + [summary.text for summary in workbook_summaries])
        masked_context = self.desensitizer.mask(combined_text)

        project_numbers = self.rules.extract_project_numbers(combined_text)
        confirmation = self.rules.classify_confirmation(
            source_text,
            source_name=request.source_path.name,
            evidence_type=EvidenceType.EXPORTED_EMAIL,
        )
        email_amounts = self.rules.extract_amounts(source_text)
        product_candidates = self.rules.infer_product_candidates(combined_text, catalogs)

        if not product_candidates and catalogs:
            product_candidates = [
                # Confidence is low because this is a fallback for user selection.
                self.rules.infer_product_candidates(catalog.product_name, catalogs, limit=1)[0]
                for catalog in catalogs[:1]
            ]

        products = self._products_for_drafts(product_candidates)
        if not products:
            products = [None]
        email_total = max(email_amounts) if email_amounts else None
        base_lines = self._extract_lines(workbook_paths, None)
        llm_line_assignments = (
            self.llm_splitter.assign(
                products=[product for product in products if product],
                lines=base_lines,
                context=masked_context.text,
            )
            if len(products) > 1 and base_lines
            else {}
        )

        drafts: list[QuoteDraft] = []
        for product in products:
            catalog = self._catalog_for_product(product.product_id if product else None, catalogs)
            lines = self._lines_for_product(
                workbook_paths=workbook_paths,
                product=product,
                catalog=catalog,
                base_lines=base_lines,
                llm_line_assignments=llm_line_assignments,
            )
            excel_total = self._pick_excel_total(workbook_summaries, lines, prefer_line_sum=len(products) > 1)
            quote_name = self._build_quote_name(parsed_email.subject, workbook_paths)
            if len(products) > 1 and product:
                quote_name = f"{quote_name or request.source_path.stem}-{product.product_name}"

            draft = QuoteDraft(
                draft_id=uuid.uuid4().hex,
                quote_name=quote_name,
                project_no=project_numbers[0] if project_numbers else None,
                product=product,
                activity_start_date=self._extract_date(combined_text, first=True),
                activity_end_date=self._extract_date(combined_text, first=False),
                tax_rate=self._extract_tax_rate(combined_text),
                confirmation_status=confirmation.status,
                confirmation_evidence=confirmation.evidence,
                amount_reconciliation=AmountReconciliation(
                    excel_total_with_tax=excel_total,
                    email_total_with_tax=email_total,
                ),
                lines=lines,
                source_files=[str(request.source_path)]
                + [str(path) for path in workbook_paths]
                + [str(path) for path in image_paths],
            )
            self.validator.validate(draft)
            drafts.append(draft)
        return drafts

    def _lines_for_product(
        self,
        *,
        workbook_paths: list[Path],
        product,
        catalog: ProductCatalog | None,
        base_lines: list[QuoteLine],
        llm_line_assignments: dict[str, list[int]],
    ) -> list[QuoteLine]:
        if product and product.product_id and product.product_id in llm_line_assignments:
            return [
                self._line_with_catalog_subject(base_lines[index], catalog)
                for index in llm_line_assignments[product.product_id]
                if 0 <= index < len(base_lines)
            ]

        lines = self._extract_lines(workbook_paths, catalog)
        if product and llm_line_assignments:
            return []
        if product:
            matched_lines = [line for line in lines if line.subject]
            return matched_lines or lines
        return lines

    def _line_with_catalog_subject(
        self, line: QuoteLine, catalog: ProductCatalog | None
    ) -> QuoteLine:
        subject = self.rules.match_subject(line.description or line.raw_name, catalog)
        return replace(line, subject=subject)

    @staticmethod
    def _products_for_drafts(product_candidates) -> list:
        if not product_candidates:
            return []
        top_confidence = product_candidates[0].confidence
        strong = [
            candidate
            for candidate in product_candidates
            if candidate.product_id
            and candidate.confidence >= 0.55
            and top_confidence - candidate.confidence <= 0.24
        ]
        return strong[:5] or product_candidates[:1]

    @staticmethod
    def _catalog_for_product(product_id: str | None, catalogs: list[ProductCatalog]) -> ProductCatalog | None:
        if not product_id:
            return None
        for catalog in catalogs:
            if catalog.product_id == product_id:
                return catalog
        return None

    def _extract_lines(self, workbook_paths: list[Path], catalog: ProductCatalog | None) -> list[QuoteLine]:
        lines: list[QuoteLine] = []
        for path in workbook_paths:
            workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(
                    min_row=1,
                    max_row=min(sheet.max_row, 120),
                    min_col=1,
                    max_col=min(sheet.max_column, 20),
                    values_only=True,
                ):
                    cells = [self._text(value) for value in row]
                    joined = " ".join(cell for cell in cells if cell)
                    if self._looks_like_header(cells):
                        continue
                    if not joined or not any(keyword in joined for keyword in LINE_KEYWORDS):
                        continue
                    amount = self._last_amount(row)
                    if amount is None and not any(keyword in joined for keyword in ["资金占用", "税"]):
                        continue
                    raw_name = self._line_name(cells)
                    if not raw_name:
                        continue
                    subject = self.rules.match_subject(joined, catalog)
                    lines.append(
                        QuoteLine(
                            raw_name=raw_name,
                            description=joined[:300],
                            amount_with_tax=amount,
                            subject=subject,
                            evidence=EvidenceRef(
                                evidence_type=EvidenceType.EXCEL,
                                source_name=path.name,
                                source_path=str(path),
                                location=sheet.title,
                            ),
                        )
                    )
        return self._dedupe_lines(lines)

    @staticmethod
    def _text(value: object) -> str:
        if value is None:
            return ""
        return re.sub(r"\s+", " ", str(value)).strip()

    @staticmethod
    def _last_amount(row: tuple[object, ...]) -> float | None:
        numeric_values: list[float] = []
        for value in row:
            if isinstance(value, int | float):
                if abs(float(value)) >= 1:
                    numeric_values.append(float(value))
            elif isinstance(value, str):
                cleaned = value.replace(",", "").replace("￥", "").strip()
                try:
                    parsed = float(cleaned)
                except ValueError:
                    continue
                if abs(parsed) >= 1:
                    numeric_values.append(parsed)
        meaningful = [value for value in numeric_values if abs(value) > 1]
        return meaningful[-1] if meaningful else None

    @staticmethod
    def _looks_like_header(cells: list[str]) -> bool:
        joined = " ".join(cells)
        header_terms = ["项目名称", "未税单价", "含税单价", "报价科目", "成本科目", "功能说明"]
        return sum(1 for term in header_terms if term in joined) >= 2

    @staticmethod
    def _line_name(cells: list[str]) -> str | None:
        for cell in cells:
            if any(keyword in cell for keyword in LINE_KEYWORDS) and len(cell) <= 40:
                return cell
        return None

    @staticmethod
    def _dedupe_lines(lines: list[QuoteLine]) -> list[QuoteLine]:
        seen: set[tuple[str, float | None]] = set()
        result: list[QuoteLine] = []
        for line in lines:
            key = (line.raw_name, line.amount_with_tax)
            if key in seen:
                continue
            seen.add(key)
            result.append(line)
        return result[:80]

    @staticmethod
    def _pick_excel_total(
        summaries, lines: list[QuoteLine], *, prefer_line_sum: bool = False
    ) -> float | None:
        line_amounts = [line.amount_with_tax for line in lines if line.amount_with_tax is not None]
        if prefer_line_sum and line_amounts:
            return sum(line_amounts)
        candidates = [amount for summary in summaries for amount in summary.amount_candidates]
        if candidates:
            return max(candidates)
        return sum(line_amounts) if line_amounts else None

    @staticmethod
    def _build_quote_name(subject: str, workbook_paths: list[Path]) -> str | None:
        if subject:
            return subject.replace("转发：", "").replace("回复:", "").replace("Re:", "").strip()
        if workbook_paths:
            return workbook_paths[0].stem
        return None

    @staticmethod
    def _extract_tax_rate(text: str) -> float | None:
        if "6%" in text or "0.06" in text:
            return 0.06
        match = re.search(r"税率[^\d]{0,8}([0-9]+(?:\.[0-9]+)?)%", text)
        if match:
            return float(match.group(1)) / 100
        return None

    @staticmethod
    def _extract_date(text: str, first: bool) -> date | None:
        matches = re.findall(r"(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})", text)
        if not matches:
            return None
        selected = matches[0 if first else -1]
        year, month, day = [int(item) for item in selected]
        try:
            return date(year, month, day)
        except ValueError:
            return None
