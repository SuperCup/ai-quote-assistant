from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from quote_assistant.domain.models import QuoteDraft

SESSION_TIMEOUT = timedelta(hours=2)
MAX_RECENT_EVENTS = 12


@dataclass(slots=True)
class ConversationMemory:
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_activity_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    ended_at: datetime | None = None
    summary: str = ""
    recent_events: list[str] = field(default_factory=list)

    @property
    def is_ended(self) -> bool:
        return self.ended_at is not None

    def is_inactive(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(UTC)
        return now - self.last_activity_at >= SESSION_TIMEOUT

    def touch(self, now: datetime | None = None) -> None:
        self.last_activity_at = now or datetime.now(UTC)

    def record_user_text(self, text: str) -> None:
        self._append_event(f"用户输入: {self._compact(text)}")

    def record_drafts(self, drafts: list[QuoteDraft]) -> None:
        if not drafts:
            self._append_event("系统未生成报价单草稿")
            return
        blocked = sum(1 for draft in drafts if draft.is_blocked)
        products = ", ".join(
            draft.product.product_name for draft in drafts if draft.product and draft.product.product_name
        )
        self._append_event(
            f"系统生成 {len(drafts)} 份报价单草稿；阻塞 {blocked} 份；产品: {products or '未确认'}"
        )

    def end(self, reason: str, now: datetime | None = None) -> None:
        self.ended_at = now or datetime.now(UTC)
        self._append_event(f"会话结束: {reason}")

    def new_session(self) -> ConversationMemory:
        return ConversationMemory()

    def context_for_model(self) -> str:
        parts = [
            f"session_id={self.session_id}",
            f"started_at={self.started_at.isoformat()}",
            f"last_activity_at={self.last_activity_at.isoformat()}",
        ]
        if self.summary:
            parts.append(f"summary={self.summary}")
        if self.recent_events:
            parts.append("recent_events:\n" + "\n".join(f"- {item}" for item in self.recent_events))
        return "\n".join(parts)

    def _append_event(self, event: str) -> None:
        self.recent_events.append(event)
        if len(self.recent_events) > MAX_RECENT_EVENTS:
            overflow = self.recent_events[:-MAX_RECENT_EVENTS]
            self.summary = self._compact("；".join([self.summary, *overflow]).strip("；"))
            self.recent_events = self.recent_events[-MAX_RECENT_EVENTS:]

    @staticmethod
    def _compact(text: str, limit: int = 160) -> str:
        normalized = " ".join(text.split())
        return normalized if len(normalized) <= limit else normalized[: limit - 1] + "…"


def issue_follow_up_lines(drafts: list[QuoteDraft]) -> list[str]:
    lines: list[str] = []
    seen: set[tuple[int, str, str]] = set()
    for index, draft in enumerate(drafts, start=1):
        for issue in draft.issues:
            key = (index, issue.code, issue.message)
            if key in seen:
                continue
            seen.add(key)
            severity = "必须补充" if issue.severity.value == "blocker" else "建议核对"
            lines.append(f"草稿 {index} · {severity} · {issue.message}")
    return lines
