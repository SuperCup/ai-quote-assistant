from __future__ import annotations

from quote_assistant.domain.models import (
    ConfirmationStatus,
    QuoteDraft,
    ValidationIssue,
    ValidationSeverity,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"}


class QuoteDraftValidator:
    def validate(self, draft: QuoteDraft) -> QuoteDraft:
        draft.issues = []
        if not draft.project_no:
            draft.issues.append(
                ValidationIssue(
                    code="missing_project_no",
                    field="project_no",
                    severity=ValidationSeverity.BLOCKER,
                    message="缺少项目号，需要业务人员补充；如无项目号，需确认是否代为创建项目。",
                )
            )
        if not draft.product or not draft.product.product_id:
            draft.issues.append(
                ValidationIssue(
                    code="missing_product",
                    field="product",
                    severity=ValidationSeverity.BLOCKER,
                    message="未能确认 PMS 产品，需要业务人员选择产品。",
                )
            )
        if draft.confirmation_status != ConfirmationStatus.CONFIRMED:
            draft.issues.append(
                ValidationIssue(
                    code="invalid_confirmation",
                    field="confirmation_status",
                    severity=ValidationSeverity.BLOCKER,
                    message="未找到有效客户确认邮件，或确认表述存在附加条件。",
                )
            )
        if (
            draft.confirmation_evidence
            and draft.confirmation_evidence.evidence_type.value == "screenshot"
        ):
            draft.issues.append(
                ValidationIssue(
                    code="screenshot_confirmation_not_allowed",
                    field="confirmation_evidence",
                    severity=ValidationSeverity.BLOCKER,
                    message="截图不能作为客户确认凭证，请提供导出的客户确认邮件。",
                )
            )
        if not draft.amount_reconciliation.is_consistent:
            draft.issues.append(
                ValidationIssue(
                    code="amount_mismatch",
                    field="amount_reconciliation",
                    severity=ValidationSeverity.BLOCKER,
                    message="Excel 计算金额与邮件正文金额不一致，需要补充最终确认邮件或确认金额口径。",
                )
            )
        if not draft.lines:
            draft.issues.append(
                ValidationIssue(
                    code="missing_quote_lines",
                    field="lines",
                    severity=ValidationSeverity.WARNING,
                    message="未抽取到报价明细，草稿需要人工补录明细。",
                )
            )
        if self._has_image_source(draft):
            draft.issues.append(
                ValidationIssue(
                    code="image_quote_may_be_unparsed",
                    field="source_files",
                    severity=ValidationSeverity.WARNING,
                    message="邮件包含图片附件，当前未做 OCR；如报价信息在图片中，需要人工核对避免遗漏。",
                )
            )
        for line in draft.lines:
            if not line.subject:
                draft.issues.append(
                    ValidationIssue(
                        code="missing_subject",
                        field="lines.subject",
                        severity=ValidationSeverity.WARNING,
                        message=f"报价行 `{line.raw_name}` 未匹配到科目，需要人工确认。",
                    )
                )
        return draft

    @staticmethod
    def _has_image_source(draft: QuoteDraft) -> bool:
        return any(source.lower().endswith(tuple(IMAGE_EXTENSIONS)) for source in draft.source_files)
