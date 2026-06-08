from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class WeComIncomingMessage:
    message_id: str
    from_user: str
    message_type: str
    content: str | None = None
    media_id: str | None = None


class WeComChannel:
    """Boundary for WeCom callbacks and replies.

    Production callback encryption/decryption should be completed with WeCom's
    official crypto implementation before deployment.
    """

    def parse_plain_message(self, payload: dict) -> WeComIncomingMessage:
        return WeComIncomingMessage(
            message_id=str(payload.get("MsgId") or payload.get("msgid") or ""),
            from_user=str(payload.get("FromUserName") or payload.get("from_user") or ""),
            message_type=str(payload.get("MsgType") or payload.get("msgtype") or ""),
            content=payload.get("Content") or payload.get("content"),
            media_id=payload.get("MediaId") or payload.get("media_id"),
        )

    async def send_text(self, user_id: str, content: str) -> None:
        # Wire this to WeCom send application message API after credentials are configured.
        _ = user_id
        _ = content
