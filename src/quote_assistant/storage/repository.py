from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class JsonDraftRepository:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, draft_id: str, payload: dict[str, Any]) -> Path:
        path = self.base_dir / f"{draft_id}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def get(self, draft_id: str) -> dict[str, Any] | None:
        path = self.base_dir / f"{draft_id}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
