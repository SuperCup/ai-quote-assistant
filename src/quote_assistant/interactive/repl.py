from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

from quote_assistant.config import Settings, get_settings
from quote_assistant.domain.models import ProcessingRequest, QuoteDraft
from quote_assistant.extraction.orchestrator import QuoteProcessingService
from quote_assistant.interactive.formatting import format_follow_up_prompt, format_process_result
from quote_assistant.interactive.manual_quote import (
    ManualQuoteDraftBuilder,
    build_manual_request_prompt,
    is_manual_quote_intent,
    looks_like_plain_message,
)
from quote_assistant.interactive.paths import normalize_input_path
from quote_assistant.interactive.session_memory import ConversationMemory
from quote_assistant.pms.adapter import PmsDraftAdapter
from quote_assistant.storage.repository import JsonDraftRepository

DEFAULT_TEMPLATE_DIR = Path(
    os.getenv(
        "SUBJECT_TEMPLATE_DIR",
        "/Users/luffy/Desktop/同步空间/自动化项目管理/产品科目模板",
    )
)

BANNER = """
AI 报价助手 · 交互模式
────────────────────────────────────────────────────────
拖入或粘贴本地 .eml 路径后回车，即可解析并生成 PMS 草稿预览。
输入 help 查看命令；exit / quit 退出。

常用命令:
  help              显示帮助
  template [目录]   查看或设置产品科目模板目录
  json on|off       解析后是否附带完整 JSON
  save on|off       是否写入本地 PMS dry-run 草稿
  last              重复显示上一次解析结果
  issues            仅显示上次草稿的阻塞项
  lines [N]         显示第 N 份草稿明细（默认 1）
  memory            显示当前会话记忆摘要
"""


class InteractiveSession:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.service = QuoteProcessingService(settings)
        self.template_dir: Path | None = (
            DEFAULT_TEMPLATE_DIR if DEFAULT_TEMPLATE_DIR.is_dir() else None
        )
        self.json_output = False
        self.save_drafts = True
        self.awaiting_manual_quote = False
        self.memory = ConversationMemory()
        self.last_source: Path | None = None
        self.last_drafts: list[QuoteDraft] = []

    def run(self) -> None:
        self._enable_readline()
        print(BANNER.strip())
        if self.template_dir:
            print(f"科目模板目录: {self.template_dir}")
        else:
            print("科目模板目录: 未设置（可用 template <路径> 指定）")
        print("")

        while True:
            try:
                line = input("报价助手> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n再见。")
                break
            if not line:
                continue
            self._prepare_session_for_input(line)
            if self._handle_command(line):
                continue
            path = normalize_input_path(line)
            if path is None:
                self._handle_plain_text(line)
                continue
            self._process_email(path)

    def _prepare_session_for_input(self, line: str) -> None:
        if self.memory.is_ended:
            print("上一期报价会话已结束，已为你开启新的会话。")
            self.memory = self.memory.new_session()
            self.awaiting_manual_quote = False
        elif self.memory.is_inactive():
            self.memory.end("超过 2 小时无应答")
            print("上一期报价会话已因超过 2 小时无应答而结束，已为你开启新的会话。")
            self.memory = self.memory.new_session()
            self.awaiting_manual_quote = False
        self.memory.touch()
        self.memory.record_user_text(line)

    def _handle_plain_text(self, text: str) -> None:
        if self.awaiting_manual_quote or is_manual_quote_intent(text):
            if not self.awaiting_manual_quote and not self._has_minimum_manual_quote_info(text):
                self.awaiting_manual_quote = True
                print(build_manual_request_prompt())
                return
            self._process_manual_quote(text)
            self.awaiting_manual_quote = False
            return

        if looks_like_plain_message(text):
            print("请导出对客报价确认邮件，并把 .eml 文件上传/拖入当前会话框后回车。")
            print("如果没有附件、希望直接提供信息创建报价，请回复“没有附件，直接创建报价单”。")
            return

        print("未识别到有效的 .eml 文件路径。请拖入文件或粘贴完整路径。")
        print("输入 help 查看用法。")

    def _process_email(self, path: Path) -> None:
        print(f"\n正在解析: {path.name} …")
        try:
            drafts = self.service.process(
                ProcessingRequest(
                    source_path=path,
                    subject_template_dir=self.template_dir,
                )
            )
        except Exception as exc:
            print(f"解析失败: {exc}")
            if os.getenv("QUOTE_ASSISTANT_DEBUG"):
                traceback.print_exc()
            return

        self.last_source = path
        self.last_drafts = drafts

        if self.save_drafts and drafts:
            repository = JsonDraftRepository(self.settings.local_data_dir / "pms_drafts")
            adapter = PmsDraftAdapter(repository)
            for draft in drafts:
                result = adapter.create_quote_draft(draft)
                print(f"PMS dry-run: {result.message}")

        print(format_process_result(drafts, source=path))
        self._print_follow_up_and_close_session(drafts)

        if self.json_output and drafts:
            print(json.dumps([draft.to_dict() for draft in drafts], ensure_ascii=False, indent=2))

    def _process_manual_quote(self, text: str) -> None:
        print("\n正在根据你提供的文字生成手工报价草稿 …")
        print("提醒：当前输入不包含导出的客户确认邮件凭证，后续可能会被财务驳回。")
        builder = ManualQuoteDraftBuilder(self.settings, self.template_dir)
        drafts = builder.build(text)
        self.last_source = Path("manual-terminal-input")
        self.last_drafts = drafts

        if self.save_drafts and drafts:
            repository = JsonDraftRepository(self.settings.local_data_dir / "pms_drafts")
            adapter = PmsDraftAdapter(repository)
            for draft in drafts:
                result = adapter.create_quote_draft(draft)
                print(f"PMS dry-run: {result.message}")

        print(format_process_result(drafts, source=Path("手工输入")))
        self._print_follow_up_and_close_session(drafts)
        if self.json_output and drafts:
            print(json.dumps([draft.to_dict() for draft in drafts], ensure_ascii=False, indent=2))

    def _print_follow_up_and_close_session(self, drafts: list[QuoteDraft]) -> None:
        follow_up = format_follow_up_prompt(drafts)
        if follow_up:
            print(follow_up)
        self.memory.record_drafts(drafts)
        if drafts:
            self.memory.end("已生成报价单草稿")
            print("\n【会话状态】已生成报价单草稿，本期会话结束。继续输入将开启新的报价会话。")

    def _handle_command(self, line: str) -> bool:
        lower = line.lower()
        if lower in {"exit", "quit", "q"}:
            print("再见。")
            raise SystemExit(0)

        if lower == "help":
            print(BANNER.strip())
            return True

        if lower == "last":
            if not self.last_drafts:
                print("尚无解析记录。请先提供 .eml 路径。")
            else:
                assert self.last_source is not None
                print(format_process_result(self.last_drafts, source=self.last_source))
            return True

        if lower == "memory":
            print(self.memory.context_for_model())
            return True

        if lower == "issues":
            if not self.last_drafts:
                print("尚无解析记录。")
                return True
            for index, draft in enumerate(self.last_drafts, start=1):
                if not draft.issues:
                    print(f"草稿 {index}: 无阻塞项")
                    continue
                print(f"\n草稿 {index} · {draft.quote_name or draft.draft_id}")
                for issue in draft.issues:
                    print(f"  [{issue.severity.value}] {issue.code}: {issue.message}")
            return True

        if lower.startswith("lines"):
            parts = line.split()
            draft_index = 1
            if len(parts) > 1 and parts[1].isdigit():
                draft_index = int(parts[1])
            if not self.last_drafts:
                print("尚无解析记录。")
                return True
            if draft_index < 1 or draft_index > len(self.last_drafts):
                print(f"草稿序号无效，当前共 {len(self.last_drafts)} 份。")
                return True
            draft = self.last_drafts[draft_index - 1]
            if not draft.lines:
                print("该草稿无明细行。")
                return True
            print(f"\n草稿 {draft_index} 明细 (共 {len(draft.lines)} 行):")
            for line_no, item in enumerate(draft.lines, start=1):
                subject = (
                    f"{item.subject.subject_name} ({item.subject.subject_code})"
                    if item.subject
                    else "待匹配"
                )
                amount = item.amount_with_tax
                amount_text = f"{amount:,.2f}" if amount is not None else "-"
                print(f"  {line_no:02d}. {item.raw_name}")
                print(f"      科目: {subject}  含税: {amount_text}")
            return True

        if lower.startswith("template"):
            parts = line.split(maxsplit=1)
            if len(parts) == 1:
                if self.template_dir:
                    print(f"当前科目模板目录: {self.template_dir}")
                else:
                    print("当前未设置科目模板目录。")
                return True
            candidate = Path(parts[1].strip("'\"")).expanduser()
            if not candidate.is_dir():
                print(f"目录不存在: {candidate}")
                return True
            self.template_dir = candidate.resolve()
            print(f"已设置科目模板目录: {self.template_dir}")
            return True

        if lower.startswith("json"):
            return self._toggle_flag(line, "json_output", "JSON 输出")

        if lower.startswith("save"):
            return self._toggle_flag(line, "save_drafts", "PMS dry-run 保存")

        return False

    @staticmethod
    def _has_minimum_manual_quote_info(text: str) -> bool:
        has_project = "SG-" in text.upper() or "BQ-" in text.upper()
        has_amount = any(char.isdigit() for char in text) and any(
            marker in text for marker in ["元", "金额", "报价", "费用", "含税"]
        )
        has_product = any(
            keyword in text
            for keyword in [
                "美团",
                "淘宝闪购",
                "京东到家",
                "微信小店",
                "微信支付",
                "支付宝",
                "抖音",
                "多点",
                "广告",
                "运营",
            ]
        )
        return has_project and has_amount and has_product

    def _toggle_flag(self, line: str, attr: str, label: str) -> bool:
        parts = line.split()
        if len(parts) == 1:
            current = getattr(self, attr)
            print(f"{label}: {'开启' if current else '关闭'}")
            return True
        value = parts[1].lower()
        if value in {"on", "1", "true", "yes"}:
            setattr(self, attr, True)
        elif value in {"off", "0", "false", "no"}:
            setattr(self, attr, False)
        else:
            print("用法: json on|off  或  save on|off")
            return True
        current = getattr(self, attr)
        print(f"{label}已{'开启' if current else '关闭'}")
        return True

    @staticmethod
    def _enable_readline() -> None:
        try:
            import readline  # noqa: F401
        except ImportError:
            return


def run_interactive() -> None:
    settings = get_settings()
    session = InteractiveSession(settings)
    try:
        session.run()
    except SystemExit:
        sys.exit(0)
