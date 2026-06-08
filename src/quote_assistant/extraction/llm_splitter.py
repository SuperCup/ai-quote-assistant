from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass

from quote_assistant.domain.models import ProductCandidate, QuoteLine
from quote_assistant.llm.provider import LlmProvider


@dataclass(slots=True)
class LineProductAssignment:
    line_index: int
    product_id: str
    confidence: float = 0.0
    reason: str | None = None


class LlmQuoteLineSplitter:
    """Ask the LLM to assign already extracted quote lines to validated product IDs."""

    def __init__(self, provider: LlmProvider) -> None:
        self.provider = provider

    def assign(
        self,
        *,
        products: list[ProductCandidate],
        lines: list[QuoteLine],
        context: str,
    ) -> dict[str, list[int]]:
        if len(products) <= 1 or not lines:
            return {}
        response = self._complete_json(
            system_prompt=_system_prompt(),
            user_prompt=_user_prompt(products=products, lines=lines, context=context),
        )
        assignments = _parse_assignments(response, products=products, line_count=len(lines))
        grouped: dict[str, list[int]] = {}
        for assignment in assignments:
            grouped.setdefault(assignment.product_id, []).append(assignment.line_index)
        return grouped

    def _complete_json(self, *, system_prompt: str, user_prompt: str) -> str:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            try:
                result = asyncio.run(self.provider.complete_json(system_prompt, user_prompt))
            except Exception:
                return "{}"
            return result.content
        # The current service is sync. If called from an active event loop, skip LLM
        # rather than blocking or nesting loops.
        return "{}"


def _system_prompt() -> str:
    return (
        "你是报价单拆分助手。你的任务只是在已抽取的报价行和已验证的 PMS 产品之间做归属判断。"
        "不得创造产品、不得创造金额、不得修改报价行内容。"
        "只返回 JSON，格式为："
        "{\"assignments\":[{\"line_index\":0,\"product_id\":\"55\",\"confidence\":0.9,\"reason\":\"...\"}]}"
    )


def _user_prompt(
    *,
    products: list[ProductCandidate],
    lines: list[QuoteLine],
    context: str,
) -> str:
    product_payload = [
        {
            "product_id": product.product_id,
            "product_name": product.product_name,
            "reason": product.reason,
        }
        for product in products
        if product.product_id
    ]
    line_payload = [
        {
            "line_index": index,
            "raw_name": line.raw_name,
            "description": line.description,
            "amount_with_tax": line.amount_with_tax,
        }
        for index, line in enumerate(lines)
    ]
    payload = {
        "instruction": "请把每一条报价行归属到最匹配的一个 product_id。无法判断的行不要分配。",
        "products": product_payload,
        "quote_lines": line_payload,
        "context": context[:6000],
    }
    return json.dumps(payload, ensure_ascii=False)


def _parse_assignments(
    content: str,
    *,
    products: list[ProductCandidate],
    line_count: int,
) -> list[LineProductAssignment]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []
    valid_product_ids = {product.product_id for product in products if product.product_id}
    assignments: list[LineProductAssignment] = []
    seen: set[int] = set()
    for item in data.get("assignments", []):
        if not isinstance(item, dict):
            continue
        line_index = item.get("line_index")
        product_id = str(item.get("product_id") or "")
        if not isinstance(line_index, int):
            continue
        if line_index < 0 or line_index >= line_count or line_index in seen:
            continue
        if product_id not in valid_product_ids:
            continue
        confidence = item.get("confidence", 0.0)
        try:
            confidence_value = float(confidence)
        except (TypeError, ValueError):
            confidence_value = 0.0
        assignments.append(
            LineProductAssignment(
                line_index=line_index,
                product_id=product_id,
                confidence=confidence_value,
                reason=str(item.get("reason") or "")[:200] or None,
            )
        )
        seen.add(line_index)
    return assignments
