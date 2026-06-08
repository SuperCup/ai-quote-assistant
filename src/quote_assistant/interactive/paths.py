from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote, urlparse

# Absolute path ending in .eml; allows backslash-escaped chars until .eml
_EML_PATH_RE = re.compile(r"(/(?:\\.|[^\s])+?\.eml)\s*$", re.IGNORECASE)
_PROMPT_PREFIX_RE = re.compile(r"^\[?报价助手\s*>\s*", re.IGNORECASE)


def normalize_input_path(text: str) -> Path | None:
    """Parse a terminal line (incl. macOS drag-drop) into an existing .eml path."""
    stripped = _strip_wrapping(text.strip())
    if not stripped:
        return None

    stripped = _PROMPT_PREFIX_RE.sub("", stripped).strip()

    candidates: list[str] = []
    if stripped.lower().startswith("file://"):
        candidates.append(unquote(urlparse(stripped).path))

    candidates.append(stripped)
    candidates.append(_unescape_terminal(stripped))

    match = _EML_PATH_RE.search(stripped)
    if match:
        fragment = match.group(1)
        candidates.append(fragment)
        candidates.append(_unescape_terminal(fragment))

    seen: set[str] = set()
    for raw in candidates:
        cleaned = _strip_wrapping(_unescape_terminal(raw))
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        path = Path(cleaned).expanduser()
        if path.suffix.lower() == ".eml" and path.is_file():
            return path.resolve()
    return None


def _unescape_terminal(value: str) -> str:
    """Undo zsh/bash escapes added when dragging files into the terminal."""
    chars: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if char == "\\" and index + 1 < len(value):
            chars.append(value[index + 1])
            index += 2
            continue
        chars.append(char)
        index += 1
    return "".join(chars)


def _strip_wrapping(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value
