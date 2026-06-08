# AI Coding Agent Guide

This repository is intended to be maintained by Codex, Cursor, Claude Code, Copilot, or other AI coding tools.

## Ground Rules

- Keep business logic in `src/quote_assistant/extraction`, `validation`, and `pms`.
- Do not let LLM output write directly to PMS. Always pass through validation and dictionary mapping.
- Treat source emails and attachments as audit evidence. Do not overwrite or mutate original files.
- Keep adapters replaceable: WeCom, LLM providers, and PMS should stay behind interfaces.
- Add tests for rules whenever changing product inference, confirmation classification, subject matching, or amount validation.

## Key Files

- Product requirements: `docs/PRD.md`
- Architecture: `docs/ARCHITECTURE.md`
- AI maintenance notes: `docs/AI_MAINTENANCE_GUIDE.md`
- Domain model: `src/quote_assistant/domain/models.py`
- Main orchestration: `src/quote_assistant/extraction/orchestrator.py`
- PMS adapter: `src/quote_assistant/pms/adapter.py`

## Current Known Gaps

- Real PMS APIs are not available yet. Use `PmsDraftAdapter` until the PMS team provides endpoints.
- WeCom encrypted callback verification is scaffolded but should be completed with the official crypto library before production.
- OCR/multimodal extraction is intentionally routed through the LLM layer and should remain optional.
