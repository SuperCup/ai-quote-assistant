from quote_assistant.security.desensitizer import Desensitizer


def test_desensitizer_masks_and_restores_sensitive_text() -> None:
    result = Desensitizer().mask("项目 SG-260443，联系人 13800138000，邮箱 a@example.com")

    assert "SG-260443" not in result.text
    assert "13800138000" not in result.text
    assert "a@example.com" not in result.text
    assert result.restore(result.text) == "项目 SG-260443，联系人 13800138000，邮箱 a@example.com"
