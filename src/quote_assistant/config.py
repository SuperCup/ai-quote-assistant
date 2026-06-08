import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(slots=True)
class Settings:
    app_env: str = "local"
    app_name: str = "AI Quote Assistant"
    local_data_dir: Path = Path("./local_data")

    wecom_corp_id: str | None = None
    wecom_agent_id: str | None = None
    wecom_secret: str | None = None
    wecom_callback_token: str | None = None
    wecom_encoding_aes_key: str | None = None

    llm_provider: str = "deepseek"
    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    kimi_api_key: str | None = None
    kimi_base_url: str = "https://api.moonshot.cn/v1"
    kimi_model: str = "kimi-latest"

    pms_base_url: str | None = None
    pms_client_id: str | None = None
    pms_client_secret: str | None = None
    pms_dry_run: bool = True


@lru_cache
def get_settings() -> Settings:
    load_dotenv(Path(".env"))
    settings = Settings(
        app_env=os.getenv("APP_ENV", "local"),
        app_name=os.getenv("APP_NAME", "AI Quote Assistant"),
        local_data_dir=Path(os.getenv("LOCAL_DATA_DIR", "./local_data")),
        wecom_corp_id=os.getenv("WECOM_CORP_ID") or None,
        wecom_agent_id=os.getenv("WECOM_AGENT_ID") or None,
        wecom_secret=os.getenv("WECOM_SECRET") or None,
        wecom_callback_token=os.getenv("WECOM_CALLBACK_TOKEN") or None,
        wecom_encoding_aes_key=os.getenv("WECOM_ENCODING_AES_KEY") or None,
        llm_provider=os.getenv("LLM_PROVIDER", "deepseek"),
        deepseek_api_key=os.getenv("DEEPSEEK_API_KEY") or None,
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        kimi_api_key=os.getenv("KIMI_API_KEY") or None,
        kimi_base_url=os.getenv("KIMI_BASE_URL", "https://api.moonshot.cn/v1"),
        kimi_model=os.getenv("KIMI_MODEL", "kimi-latest"),
        pms_base_url=os.getenv("PMS_BASE_URL") or None,
        pms_client_id=os.getenv("PMS_CLIENT_ID") or None,
        pms_client_secret=os.getenv("PMS_CLIENT_SECRET") or None,
        pms_dry_run=os.getenv("PMS_DRY_RUN", "true").lower() in {"1", "true", "yes"},
    )
    settings.local_data_dir.mkdir(parents=True, exist_ok=True)
    return settings


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)
