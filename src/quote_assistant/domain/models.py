from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any


class EvidenceType(StrEnum):
    EXPORTED_EMAIL = "exported_email"
    EMAIL_BODY = "email_body"
    EXCEL = "excel"
    SCREENSHOT = "screenshot"
    USER_REPLY = "user_reply"


class ConfirmationStatus(StrEnum):
    CONFIRMED = "confirmed"
    UNCLEAR = "unclear"
    REJECTED = "rejected"
    MISSING = "missing"


class ValidationSeverity(StrEnum):
    BLOCKER = "blocker"
    WARNING = "warning"
    INFO = "info"


@dataclass(slots=True)
class EvidenceRef:
    evidence_type: EvidenceType
    source_name: str
    source_path: str | None = None
    location: str | None = None
    quote: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ExtractedAttachment:
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    saved_path: str | None = None
    nested_email_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ParsedEmail:
    email_id: str
    subject: str
    sender: str
    recipients: list[str]
    sent_at: str | None
    body_text: str
    source_path: str | None = None
    attachments: list[ExtractedAttachment] = field(default_factory=list)
    nested_emails: list[ParsedEmail] = field(default_factory=list)

    def all_email_text(self) -> str:
        nested = "\n".join(item.all_email_text() for item in self.nested_emails)
        return "\n".join(part for part in [self.subject, self.body_text, nested] if part)

    def all_attachments(self) -> list[ExtractedAttachment]:
        attachments = list(self.attachments)
        for nested in self.nested_emails:
            attachments.extend(nested.all_attachments())
        return attachments

    def to_dict(self) -> dict[str, Any]:
        return {
            "email_id": self.email_id,
            "subject": self.subject,
            "sender": self.sender,
            "recipients": self.recipients,
            "sent_at": self.sent_at,
            "body_text": self.body_text,
            "source_path": self.source_path,
            "attachments": [item.to_dict() for item in self.attachments],
            "nested_emails": [item.to_dict() for item in self.nested_emails],
        }


@dataclass(slots=True)
class WorkbookCell:
    sheet_name: str
    coordinate: str
    value: Any
    formula: str | None = None


@dataclass(slots=True)
class WorkbookSummary:
    path: str
    filename: str
    sheets: list[str]
    text: str
    amount_candidates: list[float] = field(default_factory=list)
    key_cells: list[WorkbookCell] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "filename": self.filename,
            "sheets": self.sheets,
            "text": self.text,
            "amount_candidates": self.amount_candidates,
            "key_cells": [asdict(item) for item in self.key_cells],
        }


@dataclass(slots=True)
class ProductSubject:
    name: str
    code: str
    product_id: str
    parent_id: str
    subject_id: str

    @property
    def is_top_level(self) -> bool:
        return self.parent_id == "0"

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(slots=True)
class ProductCatalog:
    product_name: str
    product_id: str
    subjects: list[ProductSubject]

    @property
    def selectable_subjects(self) -> list[ProductSubject]:
        return [item for item in self.subjects if not item.is_top_level]

    def to_dict(self) -> dict[str, Any]:
        return {
            "product_name": self.product_name,
            "product_id": self.product_id,
            "subjects": [item.to_dict() for item in self.subjects],
        }


@dataclass(slots=True)
class ProductCandidate:
    product_name: str
    product_id: str | None
    confidence: float
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class SubjectCandidate:
    subject_name: str
    subject_code: str | None
    subject_id: str | None
    confidence: float
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class QuoteLine:
    raw_name: str
    description: str | None = None
    quantity: float | None = None
    unit_price_without_tax: float | None = None
    unit_price_with_tax: float | None = None
    amount_without_tax: float | None = None
    amount_with_tax: float | None = None
    tax_rate: float | None = None
    subject: SubjectCandidate | None = None
    evidence: EvidenceRef | None = None
    remark: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.subject:
            data["subject"] = self.subject.to_dict()
        if self.evidence:
            data["evidence"] = self.evidence.to_dict()
        return data


@dataclass(slots=True)
class AmountReconciliation:
    excel_total_with_tax: float | None = None
    email_total_with_tax: float | None = None
    tolerance: float = 0.01

    @property
    def is_consistent(self) -> bool:
        if self.excel_total_with_tax is None or self.email_total_with_tax is None:
            return True
        return abs(self.excel_total_with_tax - self.email_total_with_tax) <= self.tolerance

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"is_consistent": self.is_consistent}


@dataclass(slots=True)
class ValidationIssue:
    code: str
    message: str
    severity: ValidationSeverity
    field: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class QuoteDraft:
    draft_id: str
    quote_name: str | None = None
    project_no: str | None = None
    product: ProductCandidate | None = None
    customer_name: str | None = None
    activity_start_date: date | None = None
    activity_end_date: date | None = None
    tax_rate: float | None = None
    confirmation_status: ConfirmationStatus = ConfirmationStatus.MISSING
    confirmation_evidence: EvidenceRef | None = None
    amount_reconciliation: AmountReconciliation = field(default_factory=AmountReconciliation)
    lines: list[QuoteLine] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    source_files: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def is_blocked(self) -> bool:
        return any(issue.severity == ValidationSeverity.BLOCKER for issue in self.issues)

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft_id": self.draft_id,
            "quote_name": self.quote_name,
            "project_no": self.project_no,
            "product": self.product.to_dict() if self.product else None,
            "customer_name": self.customer_name,
            "activity_start_date": self.activity_start_date.isoformat() if self.activity_start_date else None,
            "activity_end_date": self.activity_end_date.isoformat() if self.activity_end_date else None,
            "tax_rate": self.tax_rate,
            "confirmation_status": self.confirmation_status.value,
            "confirmation_evidence": self.confirmation_evidence.to_dict()
            if self.confirmation_evidence
            else None,
            "amount_reconciliation": self.amount_reconciliation.to_dict(),
            "lines": [line.to_dict() for line in self.lines],
            "issues": [issue.to_dict() for issue in self.issues],
            "source_files": self.source_files,
            "created_at": self.created_at.isoformat(),
            "is_blocked": self.is_blocked,
        }


@dataclass(slots=True)
class ProcessingRequest:
    source_path: Path
    subject_template_dir: Path | None = None
    requester_user_id: str | None = None
