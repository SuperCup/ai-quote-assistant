from quote_assistant.domain.models import (
    AmountReconciliation,
    ConfirmationStatus,
    ProductCandidate,
    QuoteDraft,
)
from quote_assistant.validation.quote_validator import QuoteDraftValidator


def test_validator_blocks_amount_mismatch() -> None:
    draft = QuoteDraft(
        draft_id="d1",
        project_no="SG-260443",
        product=ProductCandidate("美团广告", "55", 0.9, "test"),
        confirmation_status=ConfirmationStatus.CONFIRMED,
        amount_reconciliation=AmountReconciliation(
            excel_total_with_tax=100.0,
            email_total_with_tax=101.0,
        ),
    )

    QuoteDraftValidator().validate(draft)

    assert any(issue.code == "amount_mismatch" for issue in draft.issues)
    assert draft.is_blocked
