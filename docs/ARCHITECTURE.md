# Architecture

## Overview

The assistant is built as a modular FastAPI service with replaceable adapters.

```mermaid
flowchart LR
  WeCom["WeCom App"] --> Channel["Channel Adapter"]
  Channel --> Ingestion["Mail / Excel Ingestion"]
  Ingestion --> Extract["Rule + LLM Extraction"]
  Extract --> Validate["Validation"]
  Validate --> PMS["PMS Adapter"]
  Validate --> Ask["WeCom Follow-up"]
  PMS --> Draft["Quote Draft"]
```

## Modules

| Module | Responsibility |
| --- | --- |
| `channels` | WeCom callbacks, file downloads, user replies |
| `ingestion` | `.eml`, Excel, attachment and product subject template parsing |
| `security` | Desensitization and sensitive data restoration |
| `llm` | DeepSeek/Kimi provider abstraction |
| `extraction` | Project/product/subject/amount extraction and orchestration |
| `validation` | Required fields, confirmation, amount and subject checks |
| `pms` | PMS draft creation, future real API integration |
| `storage` | Local draft and evidence metadata storage |
| `api` | HTTP endpoints for local development and integrations |

## Data Flow

1. `WeComChannel` receives a message.
2. `EmailParser` recursively extracts email bodies and attachments.
3. `ExcelParser` summarizes workbook sheets and formula values.
4. `SubjectTemplateLoader` loads PMS product-subject dictionaries.
5. `RuleExtractor` finds project numbers, confirmation language, product candidates and subject candidates.
6. `Desensitizer` masks sensitive values before optional LLM calls.
7. `QuoteDraftValidator` blocks unsafe drafts.
8. `PmsAdapter` creates a dry-run draft now, and will call PMS APIs later.

## Product Subject Model

Each product has a tree of subjects:

- `parentid = 0`: top-level subject.
- `parentid != 0`: child subject selectable in quotation lines.

The AI may recommend a subject, but the system must resolve it to an existing PMS `id` and `编码`.

## PMS Adapter Strategy

`PmsAdapter` is an interface. Current implementation:

- `PmsDraftAdapter`: stores dry-run draft payload locally.

Future implementation:

- `PmsHttpAdapter`: calls PMS project/product/subject/draft APIs.

## LLM Strategy

The LLM is optional and bounded:

- It receives desensitized context.
- It returns structured suggestions.
- It cannot directly create PMS records.
- Its output must pass validation and dictionary mapping.

## Error Handling

Errors should be user-actionable:

- Missing project number: ask the business user.
- No valid exported email confirmation: ask for confirmation email.
- Amount mismatch: ask for final confirmation or amount basis.
- Product ambiguity: ask user to pick from candidates.
- PMS failure: keep draft JSON and return retry guidance.
