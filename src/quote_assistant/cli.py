from __future__ import annotations

import argparse
import json
from pathlib import Path

from quote_assistant.config import get_settings
from quote_assistant.domain.models import ProcessingRequest
from quote_assistant.extraction.orchestrator import QuoteProcessingService
from quote_assistant.interactive.repl import run_interactive


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="quote-assistant",
        description="AI 报价助手命令行工具",
    )
    subcommands = parser.add_subparsers(dest="command")

    subcommands.add_parser(
        "chat",
        help="进入交互模式：拖入/粘贴 .eml 路径，持续解析与查看结果",
    )

    process_email = subcommands.add_parser("process-email", help="单次解析邮件并输出 JSON")
    process_email.add_argument("source_path")
    process_email.add_argument("--subject-template-dir")

    args = parser.parse_args()
    if args.command is None:
        run_interactive()
        return
    if args.command == "chat":
        run_interactive()
        return
    if args.command == "process-email":
        settings = get_settings()
        service = QuoteProcessingService(settings)
        drafts = service.process(
            ProcessingRequest(
                source_path=Path(args.source_path),
                subject_template_dir=Path(args.subject_template_dir)
                if args.subject_template_dir
                else None,
            )
        )
        print(json.dumps([draft.to_dict() for draft in drafts], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
