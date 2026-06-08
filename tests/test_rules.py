from quote_assistant.domain.models import ConfirmationStatus, ProductCatalog, ProductSubject
from quote_assistant.extraction.rules import RuleExtractor


def test_extract_project_numbers() -> None:
    extractor = RuleExtractor()
    assert extractor.extract_project_numbers("项目号：SG-260443，追加 BQ-26018371") == [
        "BQ-26018371",
        "SG-260443",
    ]


def test_extract_amounts_ignores_project_numbers() -> None:
    extractor = RuleExtractor()
    assert extractor.extract_amounts(
        "项目号 SG-260443，活动 2026-06-01 至 2026-06-30，广告费含税金额 10000 元"
    ) == [10000.0]


def test_confirmation_positive() -> None:
    result = RuleExtractor().classify_confirmation("确认费用，请推进，谢谢", "mail.eml")
    assert result.status == ConfirmationStatus.CONFIRMED


def test_confirmation_unclear_blocks_conditional_text() -> None:
    result = RuleExtractor().classify_confirmation("原则上可以，但金额待核", "mail.eml")
    assert result.status == ConfirmationStatus.UNCLEAR


def test_product_inference_prefers_advertising_product() -> None:
    catalogs = [
        ProductCatalog("美团闪购平台代运营", "49", []),
        ProductCatalog("美团广告", "55", []),
    ]
    result = RuleExtractor().infer_product_candidates("美团闪购 RTB 广告费用", catalogs)
    assert result[0].product_name == "美团广告"
    assert result[0].product_id == "55"


def test_subject_matching_uses_catalog_subject_ids() -> None:
    catalog = ProductCatalog(
        product_name="美团广告",
        product_id="55",
        subjects=[
            ProductSubject("活动促销费", "QA08", "55", "0", "3351"),
            ProductSubject("平台广告费", "QA0804", "55", "3351", "3352"),
        ],
    )
    result = RuleExtractor().match_subject("6月 RTB 广告投放", catalog)
    assert result is not None
    assert result.subject_id == "3352"
