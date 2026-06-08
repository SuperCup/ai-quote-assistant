from pathlib import Path

from quote_assistant.config import Settings
from quote_assistant.domain.models import ProductCandidate, QuoteDraft
from quote_assistant.extraction.orchestrator import QuoteProcessingService
from quote_assistant.interactive.manual_quote import ManualQuoteDraftBuilder, is_manual_quote_intent
from quote_assistant.validation.quote_validator import QuoteDraftValidator


def test_manual_quote_intent_detects_no_attachment_request() -> None:
    assert is_manual_quote_intent("没有附件，我直接提供信息创建报价单")


def test_manual_quote_builder_creates_blocked_draft_without_email_evidence(tmp_path: Path) -> None:
    builder = ManualQuoteDraftBuilder(Settings(local_data_dir=tmp_path))
    drafts = builder.build(
        "没有附件，直接创建报价单。项目号 SG-260443，美团广告，报价单名称: 6月RTB广告，"
        "活动 2026-06-01 至 2026-06-30，税率6%，RTB广告费含税金额 10000 元"
    )

    assert len(drafts) == 1
    draft = drafts[0]
    assert draft.project_no == "SG-260443"
    assert draft.product is not None
    assert draft.lines
    assert any(issue.code == "invalid_confirmation" for issue in draft.issues)
    assert draft.is_blocked


def test_validator_warns_when_email_contains_image_attachment() -> None:
    draft = QuoteDraft(
        draft_id="d1",
        project_no="SG-260443",
        product=ProductCandidate("美团广告", "55", 0.9, "test"),
        source_files=["/tmp/quote.png"],
    )

    QuoteDraftValidator().validate(draft)

    assert any(issue.code == "image_quote_may_be_unparsed" for issue in draft.issues)


def test_orchestrator_selects_multiple_products_for_drafts(tmp_path: Path) -> None:
    service = QuoteProcessingService(Settings(local_data_dir=tmp_path))
    candidates = [
        ProductCandidate("美团广告", "55", 0.83, "美团; 广告"),
        ProductCandidate("淘宝闪购平台代运营", "46", 0.71, "淘宝闪购"),
    ]

    products = service._products_for_drafts(candidates)

    assert [product.product_id for product in products] == ["55", "46"]
