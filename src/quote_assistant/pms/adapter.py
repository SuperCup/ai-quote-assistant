from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from quote_assistant.domain.models import QuoteDraft
from quote_assistant.storage.repository import JsonDraftRepository


@dataclass(slots=True)
class PmsCreateResult:
    success: bool
    pms_draft_id: str | None
    message: str
    payload: dict


class PmsAdapter(Protocol):
    def create_quote_draft(self, draft: QuoteDraft) -> PmsCreateResult:
        ...


class PmsDraftAdapter:
    """Dry-run adapter used until PMS APIs are available."""

    def __init__(self, repository: JsonDraftRepository) -> None:
        self.repository = repository

    def create_quote_draft(self, draft: QuoteDraft) -> PmsCreateResult:
        payload = to_pms_payload(draft)
        path = self.repository.save(draft.draft_id, payload)
        return PmsCreateResult(
            success=True,
            pms_draft_id=f"dry-run:{draft.draft_id}",
            message=f"Dry-run PMS draft saved to {path}",
            payload=payload,
        )


def to_pms_payload(draft: QuoteDraft) -> dict:
    return {
        "projectNo": draft.project_no,
        "productId": draft.product.product_id if draft.product else None,
        "quoteName": draft.quote_name,
        "activityStartDate": draft.activity_start_date.isoformat()
        if draft.activity_start_date
        else None,
        "activityEndDate": draft.activity_end_date.isoformat() if draft.activity_end_date else None,
        "taxRate": draft.tax_rate,
        "customerName": draft.customer_name,
        "quoteAmountWithTax": draft.amount_reconciliation.excel_total_with_tax,
        "remark": "AI generated draft. Source evidence retained locally.",
        "quoteItems": [
            {
                "subjectId": line.subject.subject_id if line.subject else None,
                "subjectCode": line.subject.subject_code if line.subject else None,
                "subjectName": line.subject.subject_name if line.subject else None,
                "rawName": line.raw_name,
                "description": line.description,
                "quantity": line.quantity,
                "unitPriceWithoutTax": line.unit_price_without_tax,
                "unitPriceWithTax": line.unit_price_with_tax,
                "amountWithoutTax": line.amount_without_tax,
                "amountWithTax": line.amount_with_tax,
                "taxRate": line.tax_rate,
                "remark": line.remark,
            }
            for line in draft.lines
        ],
        "validationIssues": [issue.to_dict() for issue in draft.issues],
        "sourceFiles": draft.source_files,
    }
