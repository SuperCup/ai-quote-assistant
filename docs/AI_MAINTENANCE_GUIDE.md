# AI Maintenance Guide

This guide helps future AI coding tools continue development safely.

## Preserve These Boundaries

- `ingestion` parses source files only.
- `extraction` proposes business meaning.
- `validation` decides whether a draft is safe enough.
- `pms` is the only layer that talks to PMS.
- `llm` must not import PMS code or write data.

## Before Changing Rules

When changing product inference, confirmation detection, subject matching, or amount reconciliation:

1. Add or update tests in `tests/`.
2. Keep examples realistic and Chinese-friendly.
3. Avoid hardcoding one customer's private data.
4. Keep comments short and useful.

## Adding PMS APIs

1. Add request/response models in `domain/models.py` only if they are business-level.
2. Implement `PmsHttpAdapter` in `pms/adapter.py` or a sibling file.
3. Keep `PmsDraftAdapter` for local dry-run tests.
4. Add a fake adapter test before calling real PMS.

## Adding WeCom Production Callback

The scaffold currently exposes channel boundaries. Before production:

- Complete encrypted callback verification using the official WeCom crypto implementation.
- Store temporary media files under `LOCAL_DATA_DIR`.
- Add replay protection and message idempotency.

## Adding OCR or Multimodal Parsing

Screenshots cannot serve as customer confirmation evidence. They may only help parse quotation tables.

Recommended flow:

1. OCR/image model extracts candidate table.
2. System marks evidence as `screenshot`.
3. Validator blocks confirmation if no exported email exists.

## Useful Commands

```bash
pip install -e ".[dev]"
pytest
ruff check .
uvicorn quote_assistant.main:app --reload
```
