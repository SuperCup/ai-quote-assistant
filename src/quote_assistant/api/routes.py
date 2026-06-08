from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from quote_assistant.config import Settings, get_settings
from quote_assistant.domain.models import ProcessingRequest
from quote_assistant.extraction.orchestrator import QuoteProcessingService
from quote_assistant.pms.adapter import PmsDraftAdapter
from quote_assistant.storage.repository import JsonDraftRepository

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(get_settings)]


class LocalEmailRequest(BaseModel):
    source_path: str = Field(..., description="Path to exported .eml file")
    subject_template_dir: str | None = Field(None, description="Path to product subject templates")


class WeComCallbackProbe(BaseModel):
    msg_signature: str | None = None
    timestamp: str | None = None
    nonce: str | None = None
    echostr: str | None = None


@router.get("/health")
def health(settings: SettingsDep) -> dict:
    return {"ok": True, "app": settings.app_name, "env": settings.app_env}


@router.get("/v1/wecom/callback")
def wecom_callback_probe(
    msg_signature: str | None = None,
    timestamp: str | None = None,
    nonce: str | None = None,
    echostr: str | None = None,
) -> dict:
    return {
        "status": "scaffold_only",
        "message": "WeCom encrypted callback verification is not enabled yet. Configure this route after adding official WeCom crypto handling.",
        "probe": WeComCallbackProbe(
            msg_signature=msg_signature,
            timestamp=timestamp,
            nonce=nonce,
            echostr=echostr,
        ).model_dump(),
    }


@router.post("/v1/process/local-email")
def process_local_email(
    payload: LocalEmailRequest,
    settings: SettingsDep,
) -> dict:
    service = QuoteProcessingService(settings)
    drafts = service.process(
        ProcessingRequest(
            source_path=Path(payload.source_path),
            subject_template_dir=Path(payload.subject_template_dir)
            if payload.subject_template_dir
            else None,
        )
    )
    repository = JsonDraftRepository(settings.local_data_dir / "pms_drafts")
    adapter = PmsDraftAdapter(repository)
    results = [adapter.create_quote_draft(draft) for draft in drafts]
    return {
        "drafts": [draft.to_dict() for draft in drafts],
        "pmsResults": [
            {
                "success": result.success,
                "pmsDraftId": result.pms_draft_id,
                "message": result.message,
            }
            for result in results
        ],
    }
