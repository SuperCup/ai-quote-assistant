from pathlib import Path

from quote_assistant.interactive.paths import normalize_input_path


def test_normalize_quoted_path(tmp_path: Path) -> None:
    email = tmp_path / "报价 确认.eml"
    email.write_text("From: test@test.com\n\nbody", encoding="utf-8")
    assert normalize_input_path(f"'{email}'") == email.resolve()


def test_normalize_escaped_spaces(tmp_path: Path) -> None:
    folder = tmp_path / "auto quote"
    folder.mkdir()
    email = folder / "mail.eml"
    email.write_text("From: test@test.com\n\nbody", encoding="utf-8")
    assert normalize_input_path(str(email).replace(" ", "\\ ")) == email.resolve()


def test_normalize_file_url(tmp_path: Path) -> None:
    email = tmp_path / "nested.eml"
    email.write_text("From: test@test.com\n\nbody", encoding="utf-8")
    url = email.as_uri()
    assert normalize_input_path(url) == email.resolve()


def test_normalize_macos_drag_special_chars(tmp_path: Path) -> None:
    email = tmp_path / "【报价单】康师傅面淘宝闪购&京东到家2026年6月O2O(5).eml"
    email.write_text("From: test@test.com\n\nbody", encoding="utf-8")
    raw = str(email)
    escaped = raw.replace("&", "\\&").replace("(", "\\(").replace(")", "\\)")
    assert normalize_input_path(escaped) == email.resolve()


def test_normalize_macos_drag_brackets_and_spaces(tmp_path: Path) -> None:
    email = tmp_path / "Re  [EXTERNAL] 【报价待确认】26年6-7月嘉士伯.eml"
    email.write_text("From: test@test.com\n\nbody", encoding="utf-8")
    raw = str(email)
    escaped = (
        raw.replace(" ", "\\ ")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )
    assert normalize_input_path(escaped) == email.resolve()


def test_normalize_strips_prompt_prefix(tmp_path: Path) -> None:
    email = tmp_path / "mail.eml"
    email.write_text("From: test@test.com\n\nbody", encoding="utf-8")
    assert normalize_input_path(f"[报价助手 > {email}") == email.resolve()
