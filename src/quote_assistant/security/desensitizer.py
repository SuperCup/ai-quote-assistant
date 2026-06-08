from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(slots=True)
class DesensitizedText:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)

    def restore(self, value: str) -> str:
        restored = value
        for token, original in self.mapping.items():
            restored = restored.replace(token, original)
        return restored


class Desensitizer:
    EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
    PHONE_RE = re.compile(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)")
    PROJECT_RE = re.compile(r"\b(?:SG|BQ)-\d{5,}\b", re.IGNORECASE)
    CONTRACT_RE = re.compile(r"\b[A-Z]{2,}[A-Z0-9-]{6,}\b")

    def mask(self, text: str) -> DesensitizedText:
        masked = text
        mapping: dict[str, str] = {}
        patterns = [
            ("EMAIL", self.EMAIL_RE),
            ("PHONE", self.PHONE_RE),
            ("PROJECT", self.PROJECT_RE),
            ("CONTRACT", self.CONTRACT_RE),
        ]
        for label, pattern in patterns:
            masked, new_items = self._replace_pattern(masked, pattern, label, len(mapping))
            mapping.update(new_items)
        return DesensitizedText(text=masked, mapping=mapping)

    @staticmethod
    def _replace_pattern(
        text: str, pattern: re.Pattern[str], label: str, offset: int
    ) -> tuple[str, dict[str, str]]:
        mapping: dict[str, str] = {}

        def repl(match: re.Match[str]) -> str:
            token = f"<{label}_{offset + len(mapping) + 1}>"
            mapping[token] = match.group(0)
            return token

        return pattern.sub(repl, text), mapping
