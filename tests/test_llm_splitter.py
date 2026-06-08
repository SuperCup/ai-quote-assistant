from quote_assistant.config import Settings
from quote_assistant.domain.models import (
    ProductCandidate,
    ProductCatalog,
    ProductSubject,
    QuoteLine,
)
from quote_assistant.extraction.llm_splitter import LlmQuoteLineSplitter
from quote_assistant.extraction.orchestrator import QuoteProcessingService


class FakeLlmProvider:
    async def complete_json(self, system_prompt: str, user_prompt: str):
        from quote_assistant.llm.provider import LlmResponse

        return LlmResponse(
            content=(
                '{"assignments":['
                '{"line_index":0,"product_id":"55","confidence":0.95,"reason":"美团广告"},'
                '{"line_index":1,"product_id":"46","confidence":0.9,"reason":"淘宝闪购运营"}'
                "]}"
            ),
            model="fake",
            provider="fake",
        )


def test_llm_splitter_assigns_lines_to_valid_products() -> None:
    splitter = LlmQuoteLineSplitter(FakeLlmProvider())
    products = [
        ProductCandidate("美团广告", "55", 0.9, "美团; 广告"),
        ProductCandidate("淘宝闪购平台代运营", "46", 0.8, "淘宝闪购"),
    ]
    lines = [
        QuoteLine("RTB广告费", description="美团 RTB广告费", amount_with_tax=10000),
        QuoteLine("运营服务费", description="淘宝闪购运营服务费", amount_with_tax=20000),
    ]

    assignments = splitter.assign(products=products, lines=lines, context="美团和淘宝闪购报价")

    assert assignments == {"55": [0], "46": [1]}


def test_orchestrator_uses_llm_assignments_to_filter_product_lines(tmp_path) -> None:
    service = QuoteProcessingService(Settings(local_data_dir=tmp_path))
    product = ProductCandidate("美团广告", "55", 0.9, "美团; 广告")
    catalog = ProductCatalog(
        "美团广告",
        "55",
        [
            ProductSubject("平台广告费", "QA0804", "55", "0", "3352"),
            ProductSubject("RTB广告费", "QA080401", "55", "3352", "3353"),
        ],
    )
    base_lines = [
        QuoteLine("RTB广告费", description="美团 RTB广告费", amount_with_tax=10000),
        QuoteLine("运营服务费", description="淘宝闪购运营服务费", amount_with_tax=20000),
    ]

    lines = service._lines_for_product(
        workbook_paths=[],
        product=product,
        catalog=catalog,
        base_lines=base_lines,
        llm_line_assignments={"55": [0], "46": [1]},
    )

    assert len(lines) == 1
    assert lines[0].raw_name == "RTB广告费"
    assert lines[0].amount_with_tax == 10000
    assert lines[0].subject is not None
    assert lines[0].subject.subject_id == "3353"
