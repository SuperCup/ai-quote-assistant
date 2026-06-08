from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from quote_assistant.domain.models import (
    ConfirmationStatus,
    EvidenceRef,
    EvidenceType,
    ProductCandidate,
    ProductCatalog,
    SubjectCandidate,
)

PROJECT_RE = re.compile(r"\b(?:SG|BQ)-\d{5,}\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(?:￥|人民币|RMB)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:元|RMB)?")


POSITIVE_CONFIRMATION_TERMS = [
    "确认",
    "无异议",
    "没有异议",
    "请推进",
    "费用确认",
    "同意",
    "可以推进",
    "ok",
    "approved",
    "agree",
]

UNCLEAR_CONFIRMATION_TERMS = [
    "原则上",
    "待确认",
    "再确认",
    "需修改",
    "有疑问",
    "请调整",
    "待核",
    "暂缓",
]

REJECTED_CONFIRMATION_TERMS = ["不同意", "不确认", "驳回", "有误", "错误", "重新报价"]


PRODUCT_KEYWORDS: list[tuple[str, list[str]]] = [
    ("美团广告", ["美团", "广告", "rtb", "多购宝"]),
    ("美团闪购平台代运营", ["美团闪购"]),
    ("淘宝闪购广告", ["淘宝闪购", "广告", "rtb", "投放"]),
    ("淘宝闪购平台代运营", ["淘宝闪购"]),
    ("京东到家广告", ["京东到家", "广告", "投放"]),
    ("京东到家平台代运营", ["京东到家"]),
    ("微信支付电子优惠券", ["微信支付", "微信", "电子优惠券", "支付券"]),
    ("支付宝电子优惠券", ["支付宝", "支付宝电子优惠券"]),
    ("微信小店", ["微信小店"]),
    ("官方旗舰店运营", ["官旗", "官方旗舰店", "旗舰店"]),
    ("多点广告", ["多点", "广告"]),
    ("多点平台代运营", ["多点"]),
    ("抖音本地生活", ["抖音", "本地生活"]),
]


SUBJECT_KEYWORDS: list[tuple[list[str], list[str], str]] = [
    (["资金占用", "垫资"], ["资金占用服务费"], "fund occupation fee"),
    (["广告", "rtb", "投放", "多购宝", "京准通"], ["平台广告费"], "platform advertising"),
    (["核销监控", "买单核销监控"], ["优惠券核销/买单核销监控费"], "verification monitoring"),
    (["核销", "补贴", "活动促销", "促销费"], ["优惠券核销费", "活动促销费"], "promotion redemption"),
    (["创建券", "创建费", "配券", "优惠券创建"], ["优惠券创建费", "平台配券服务费"], "coupon creation"),
    (["设计", "ui", "物料"], ["UI页面设计与美化", "活动物料设计"], "design service"),
    (["配置", "执行", "平台对接", "基础服务", "运营服务"], ["活动的平台对接及相关执行服务费", "活动配置费"], "execution service"),
    (["税", "增值税"], ["增值税"], "tax"),
]


@dataclass(slots=True)
class ConfirmationResult:
    status: ConfirmationStatus
    evidence: EvidenceRef | None = None
    reason: str | None = None


class RuleExtractor:
    def extract_project_numbers(self, text: str) -> list[str]:
        values = [match.group(0).upper() for match in PROJECT_RE.finditer(text)]
        return sorted(set(values))

    def extract_amounts(self, text: str) -> list[float]:
        amounts: list[float] = []
        for match in AMOUNT_RE.finditer(text):
            prefix = text[max(0, match.start() - 4) : match.start()]
            if re.search(r"(?:SG|BQ)-\s*$", prefix, re.IGNORECASE):
                continue
            suffix = text[match.end() : match.end() + 1]
            if suffix in {"-", "/", "年", "月", "日"}:
                continue
            if prefix.endswith(("-", "/", "年", "月")):
                continue
            raw = match.group(1).replace(",", "")
            try:
                value = float(raw)
            except ValueError:
                continue
            if value >= 100:
                amounts.append(value)
        return amounts

    def classify_confirmation(
        self,
        text: str,
        source_name: str,
        evidence_type: EvidenceType = EvidenceType.EXPORTED_EMAIL,
    ) -> ConfirmationResult:
        lowered = text.lower()
        if any(term in lowered for term in REJECTED_CONFIRMATION_TERMS):
            return ConfirmationResult(
                status=ConfirmationStatus.REJECTED,
                evidence=EvidenceRef(evidence_type=evidence_type, source_name=source_name),
                reason="contains rejection or challenge wording",
            )
        if any(term in lowered for term in UNCLEAR_CONFIRMATION_TERMS):
            return ConfirmationResult(
                status=ConfirmationStatus.UNCLEAR,
                evidence=EvidenceRef(evidence_type=evidence_type, source_name=source_name),
                reason="contains conditional or unclear wording",
            )
        if any(term in lowered for term in POSITIVE_CONFIRMATION_TERMS):
            return ConfirmationResult(
                status=ConfirmationStatus.CONFIRMED,
                evidence=EvidenceRef(evidence_type=evidence_type, source_name=source_name),
                reason="contains positive confirmation wording",
            )
        return ConfirmationResult(status=ConfirmationStatus.MISSING, reason="no confirmation wording")

    def infer_product_candidates(
        self, text: str, catalogs: list[ProductCatalog], limit: int = 5
    ) -> list[ProductCandidate]:
        normalized = text.lower()
        catalog_by_name = {catalog.product_name: catalog for catalog in catalogs}
        scores: Counter[str] = Counter()
        reasons: dict[str, list[str]] = {}

        for product_name, keywords in PRODUCT_KEYWORDS:
            for keyword in keywords:
                if keyword.lower() in normalized:
                    scores[product_name] += 2 if len(keyword) >= 4 else 1
                    reasons.setdefault(product_name, []).append(keyword)

        for catalog in catalogs:
            if catalog.product_name in normalized:
                scores[catalog.product_name] += 3
                reasons.setdefault(catalog.product_name, []).append("matched product name")

        candidates: list[ProductCandidate] = []
        for product_name, score in scores.most_common(limit):
            catalog = catalog_by_name.get(product_name)
            confidence = min(0.95, 0.35 + score * 0.12)
            candidates.append(
                ProductCandidate(
                    product_name=product_name,
                    product_id=catalog.product_id if catalog else None,
                    confidence=confidence,
                    reason="; ".join(reasons.get(product_name, [])),
                )
            )
        return candidates

    def match_subject(
        self, raw_text: str, catalog: ProductCatalog | None
    ) -> SubjectCandidate | None:
        if not catalog:
            return None
        normalized = raw_text.lower()
        selectable = catalog.selectable_subjects
        by_name = {item.name: item for item in selectable}

        for subject in selectable:
            if subject.name and subject.name.lower() in normalized:
                return SubjectCandidate(
                    subject_name=subject.name,
                    subject_code=subject.code,
                    subject_id=subject.subject_id,
                    confidence=0.95,
                    reason="exact subject name match",
                )

        for keywords, preferred_names, reason in SUBJECT_KEYWORDS:
            if not any(keyword.lower() in normalized for keyword in keywords):
                continue
            for preferred_name in preferred_names:
                subject = by_name.get(preferred_name)
                if subject:
                    return SubjectCandidate(
                        subject_name=subject.name,
                        subject_code=subject.code,
                        subject_id=subject.subject_id,
                        confidence=0.82,
                        reason=reason,
                    )
        return None
