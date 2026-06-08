from datetime import UTC, datetime, timedelta

from quote_assistant.domain.models import (
    ProductCandidate,
    QuoteDraft,
    ValidationIssue,
    ValidationSeverity,
)
from quote_assistant.interactive.formatting import format_follow_up_prompt
from quote_assistant.interactive.session_memory import ConversationMemory, issue_follow_up_lines


def test_session_memory_detects_two_hour_inactivity() -> None:
    started = datetime(2026, 6, 5, 8, 0, tzinfo=UTC)
    memory = ConversationMemory(started_at=started, last_activity_at=started)

    assert not memory.is_inactive(started + timedelta(hours=1, minutes=59))
    assert memory.is_inactive(started + timedelta(hours=2))


def test_session_memory_records_drafts_and_ends() -> None:
    memory = ConversationMemory()
    draft = QuoteDraft(
        draft_id="d1",
        product=ProductCandidate("美团广告", "55", 0.9, "test"),
    )

    memory.record_user_text("创建报价单")
    memory.record_drafts([draft])
    memory.end("已生成报价单草稿")

    context = memory.context_for_model()
    assert memory.is_ended
    assert "系统生成 1 份报价单草稿" in context
    assert "会话结束" in context


def test_follow_up_prompt_is_separate_from_draft_summary() -> None:
    draft = QuoteDraft(draft_id="d1")
    draft.issues.append(
        ValidationIssue(
            code="missing_project_no",
            field="project_no",
            severity=ValidationSeverity.BLOCKER,
            message="缺少项目号，需要业务人员补充。",
        )
    )

    lines = issue_follow_up_lines([draft])
    prompt = format_follow_up_prompt([draft])

    assert lines == ["草稿 1 · 必须补充 · 缺少项目号，需要业务人员补充。"]
    assert "【补充提醒】" in prompt
    assert "缺少项目号" in prompt
