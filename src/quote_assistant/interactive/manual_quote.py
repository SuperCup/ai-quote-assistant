from __future__ import annotations

import re
import uuid
from datetime import date
from pathlib import Path

from quote_assistant.config import Settings
from quote_assistant.domain.models import (
    AmountReconciliation,
    ConfirmationStatus,
    EvidenceRef,
    EvidenceType,
    ProductCandidate,
    ProductCatalog,
    QuoteDraft,
    QuoteLine,
)
from quote_assistant.extraction.rules import RuleExtractor
from quote_assistant.ingestion.excel_parser import SubjectTemplateLoader
from quote_assistant.validation.quote_validator import QuoteDraftValidator

MANUAL_QUOTE_INTENT_TERMS = [
    "没有附件",
    "无附件",
    "没附件",
    "直接提供",
    "直接录入",
    "手工创建",
    "帮我创建报价",
    "创建报价单",
    "生成报价单",
    "创建草稿",
    "生成草稿",
]

REQUIRED_INFO_PROMPT = """请导出对客报价确认邮件，并把 .eml 文件上传/拖入当前会话。

如果确实没有附件、希望直接提供信息创建报价，我可以先生成“手工输入草稿”，但请注意：
- 没有导出的客户确认邮件作为凭证，报价后续可能会被财务驳回；
- 草稿会被标记为需要补充有效客户确认凭证。

请尽量一次性提供以下信息：
1. 项目号（如 SG-260443；没有则说明是否需要代建项目）
2. 产品/平台（如 美团广告、淘宝闪购平台代运营、微信小店）
3. 报价单名称
4. 客户名称
5. 活动开始日期和结束日期
6. 税率（如 6%）
7. 报价明细：科目/服务内容、数量、单价、含税金额
8. 客户确认情况或确认原文
"""


def is_manual_quote_intent(text: str) -> bool:
    lowered = text.lower()
    return any(term.lower() in lowered for term in MANUAL_QUOTE_INTENT_TERMS)


def looks_like_plain_message(text: str) -> bool:
    return bool(text.strip()) and not text.strip().lower().endswith(".eml")


class ManualQuoteDraftBuilder:
    def __init__(self, settings: Settings, template_dir: Path | None = None) -> None:
        self.settings = settings
        self.template_dir = template_dir
        self.rules = RuleExtractor()
        self.subject_loader = SubjectTemplateLoader()
        self.validator = QuoteDraftValidator()

    def build(self, text: str) -> list[QuoteDraft]:
        catalogs = self.subject_loader.load_directory(self.template_dir) if self.template_dir else []
        product_candidates = self.rules.infer_product_candidates(text, catalogs)
        products = self._split_products(product_candidates)
        if not products:
            products = [None]

        project_numbers = self.rules.extract_project_numbers(text)
        amounts = self.rules.extract_amounts(text)
        confirmation = self.rules.classify_confirmation(
            text,
            source_name="terminal-manual-input",
            evidence_type=EvidenceType.USER_REPLY,
        )
        dates = self._extract_dates(text)

        drafts: list[QuoteDraft] = []
        for product in products:
            catalog = self._catalog_for_product(product.product_id if product else None, catalogs)
            lines = self._build_lines(text, amounts, catalog)
            total = sum(line.amount_with_tax or 0 for line in lines) if lines else (max(amounts) if amounts else None)
            draft = QuoteDraft(
                draft_id=uuid.uuid4().hex,
                quote_name=self._extract_quote_name(text),
                project_no=project_numbers[0] if project_numbers else None,
                product=product,
                customer_name=self._extract_customer_name(text),
                activity_start_date=dates[0] if dates else None,
                activity_end_date=dates[-1] if dates else None,
                tax_rate=self._extract_tax_rate(text),
                confirmation_status=confirmation.status
                if confirmation.status == ConfirmationStatus.CONFIRMED
                else ConfirmationStatus.MISSING,
                confirmation_evidence=confirmation.evidence
                if confirmation.status == ConfirmationStatus.CONFIRMED
                else None,
                amount_reconciliation=AmountReconciliation(excel_total_with_tax=total),
                lines=lines,
                source_files=["manual:terminal-user-reply"],
            )
            self.validator.validate(draft)
            drafts.append(draft)
        return drafts

    @staticmethod
    def _split_products(candidates: list[ProductCandidate]) -> list[ProductCandidate]:
        if not candidates:
            return []
        top = candidates[0].confidence
        return [
            candidate
            for candidate in candidates
            if candidate.product_id and candidate.confidence >= 0.55 and top - candidate.confidence <= 0.24
        ][:5] or candidates[:1]

    @staticmethod
    def _catalog_for_product(product_id: str | None, catalogs: list[ProductCatalog]) -> ProductCatalog | None:
        if not product_id:
            return None
        return next((catalog for catalog in catalogs if catalog.product_id == product_id), None)

    def _build_lines(
        self, text: str, amounts: list[float], catalog: ProductCatalog | None
    ) -> list[QuoteLine]:
        line_texts = [line.strip() for line in text.splitlines() if line.strip()]
        if not line_texts:
            line_texts = [text.strip()]
        selected_lines = [
            line
            for line in line_texts
            if any(keyword in line for keyword in ["费", "服务", "广告", "运营", "配置", "金额", "报价"])
        ]
        if not selected_lines:
            selected_lines = line_texts[:1]

        values = amounts[: len(selected_lines)] or amounts[:1]
        if not values:
            return []

        quote_lines: list[QuoteLine] = []
        for index, amount in enumerate(values):
            raw = selected_lines[min(index, len(selected_lines) - 1)]
            subject = self.rules.match_subject(raw, catalog)
            quote_lines.append(
                QuoteLine(
                    raw_name=raw[:40] or "手工输入报价项",
                    description=raw[:300],
                    amount_with_tax=amount,
                    subject=subject,
                    evidence=EvidenceRef(
                        evidence_type=EvidenceType.USER_REPLY,
                        source_name="terminal-manual-input",
                    ),
                )
            )
        return quote_lines

    @staticmethod
    def _extract_quote_name(text: str) -> str:
        match = re.search(r"(?:报价单名称|名称|标题)[:：]\s*(.+)", text)
        if match:
            return match.group(1).strip()[:80]
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        return first_line[:60] or "手工输入报价单草稿"

    @staticmethod
    def _extract_customer_name(text: str) -> str | None:
        match = re.search(r"(?:客户|客户名称|客户公司)[:：]\s*([^\n，,；;]+)", text)
        return match.group(1).strip() if match else None

    @staticmethod
    def _extract_dates(text: str) -> list[date]:
        matches = re.findall(r"(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})", text)
        dates: list[date] = []
        for year, month, day in matches:
            try:
                dates.append(date(int(year), int(month), int(day)))
            except ValueError:
                continue
        return dates

    @staticmethod
    def _extract_tax_rate(text: str) -> float | None:
        if "6%" in text or "0.06" in text:
            return 0.06
        match = re.search(r"税率[^\d]{0,8}([0-9]+(?:\.[0-9]+)?)%", text)
        return float(match.group(1)) / 100 if match else None


def build_manual_request_prompt() -> str:
    return REQUIRED_INFO_PROMPT
