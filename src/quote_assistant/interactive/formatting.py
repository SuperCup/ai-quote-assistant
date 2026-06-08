from __future__ import annotations

from pathlib import Path

from quote_assistant.domain.models import QuoteDraft


def yuan(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:,.2f}"


def format_draft_summary(draft: QuoteDraft, *, index: int | None = None) -> str:
    prefix = f"草稿 {index}" if index is not None else "草稿"
    status = "需补充（阻塞）" if draft.is_blocked else "可建 PMS 草稿"
    lines = [
        "",
        "─" * 56,
        f"{prefix} · {status}",
        "─" * 56,
        f"报价单名称 : {draft.quote_name or '-'}",
        f"草稿 ID    : {draft.draft_id}",
        f"项目号     : {draft.project_no or '待补充'}",
    ]
    if draft.product:
        lines.append(
            f"PMS 产品   : {draft.product.product_name} "
            f"(id={draft.product.product_id or '-'}, 置信度={draft.product.confidence:.0%})"
        )
    else:
        lines.append("PMS 产品   : 待选择")
    lines.extend(
        [
            f"客户确认   : {draft.confirmation_status.value}",
            f"活动日期   : {draft.activity_start_date or '-'} ~ {draft.activity_end_date or '-'}",
            f"Excel 含税 : {yuan(draft.amount_reconciliation.excel_total_with_tax)}",
            f"邮件含税   : {yuan(draft.amount_reconciliation.email_total_with_tax)}",
            f"金额一致   : {'是' if draft.amount_reconciliation.is_consistent else '否'}",
        ]
    )
    if draft.lines:
        lines.append("")
        lines.append(f"报价明细 (前 8 行 / 共 {len(draft.lines)} 行):")
        for line in draft.lines[:8]:
            subject = (
                f"{line.subject.subject_name} ({line.subject.subject_code})"
                if line.subject
                else "待匹配科目"
            )
            lines.append(f"  · {line.raw_name[:40]}")
            lines.append(f"    科目: {subject}  含税: {yuan(line.amount_with_tax)}")
        if len(draft.lines) > 8:
            lines.append(f"  … 另有 {len(draft.lines) - 8} 行，输入 json 查看完整 JSON")
    lines.append("─" * 56)
    return "\n".join(lines)


def format_process_result(drafts: list[QuoteDraft], *, source: Path) -> str:
    header = [
        "",
        f"已解析: {source.name}",
        f"共生成 {len(drafts)} 份草稿",
    ]
    body = [format_draft_summary(draft, index=index + 1) for index, draft in enumerate(drafts)]
    footer = [
        "",
        "提示: 如需继续，请拖入或粘贴下一封 .eml；输入 help 查看命令。",
    ]
    return "\n".join(header + body + footer)


def format_follow_up_prompt(drafts: list[QuoteDraft]) -> str:
    from quote_assistant.interactive.session_memory import issue_follow_up_lines

    lines = issue_follow_up_lines(drafts)
    if not lines:
        return ""
    output = [
        "",
        "【补充提醒】",
        "以下信息需要单独补充或核对，请不要忽略：",
    ]
    output.extend(f"- {line}" for line in lines)
    return "\n".join(output)
