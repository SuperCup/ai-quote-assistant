from __future__ import annotations

import hashlib
import re
import uuid
from email import policy
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

from quote_assistant.domain.models import ExtractedAttachment, ParsedEmail


def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(str(value))))
    except Exception:
        return str(value)


def safe_filename(value: str, fallback: str = "attachment") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\n\r\t]+', "_", value).strip()
    return cleaned[:180] or fallback


class EmailParser:
    def parse_file(self, path: Path, output_dir: Path | None = None) -> ParsedEmail:
        data = path.read_bytes()
        return self.parse_bytes(data, source_name=path.name, source_path=path, output_dir=output_dir)

    def parse_bytes(
        self,
        data: bytes,
        source_name: str,
        source_path: Path | None = None,
        output_dir: Path | None = None,
    ) -> ParsedEmail:
        message = BytesParser(policy=policy.default).parsebytes(data)
        email_id = hashlib.sha256(data[:4096] + source_name.encode("utf-8")).hexdigest()[:16]
        parsed = ParsedEmail(
            email_id=email_id,
            subject=decode_mime_header(message.get("subject")),
            sender=decode_mime_header(message.get("from")),
            recipients=[decode_mime_header(message.get("to"))],
            sent_at=decode_mime_header(message.get("date")) or None,
            body_text=self._extract_text(message),
            source_path=str(source_path) if source_path else None,
        )

        attachment_dir: Path | None = None
        if output_dir:
            attachment_dir = output_dir / safe_filename(f"{email_id}_{source_name}")
            attachment_dir.mkdir(parents=True, exist_ok=True)

        for index, part in enumerate(message.walk()):
            filename = decode_mime_header(part.get_filename())
            if not filename:
                continue
            payload = part.get_payload(decode=True) or b""
            sha = hashlib.sha256(payload).hexdigest()
            content_type = part.get_content_type()
            saved_path = None
            if attachment_dir:
                saved = attachment_dir / f"{index:02d}_{safe_filename(filename)}"
                saved.write_bytes(payload)
                saved_path = str(saved)

            attachment = ExtractedAttachment(
                filename=filename,
                content_type=content_type,
                size_bytes=len(payload),
                sha256=sha,
                saved_path=saved_path,
            )
            parsed.attachments.append(attachment)

            if filename.lower().endswith(".eml") or content_type == "message/rfc822":
                nested = self.parse_bytes(
                    payload,
                    source_name=filename,
                    source_path=Path(saved_path) if saved_path else None,
                    output_dir=output_dir,
                )
                attachment.nested_email_id = nested.email_id
                parsed.nested_emails.append(nested)

        return parsed

    def _extract_text(self, message: EmailMessage) -> str:
        chunks: list[str] = []
        for part in message.walk():
            if part.get_filename():
                continue
            if part.get_content_type() != "text/plain":
                continue
            try:
                text = part.get_content()
            except Exception:
                payload = part.get_payload(decode=True) or b""
                text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            text = re.sub(r"\s+", " ", text).strip()
            if text:
                chunks.append(text)
        return "\n".join(chunks)


def new_processing_dir(base_dir: Path) -> Path:
    path = base_dir / "processing" / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=True)
    return path
