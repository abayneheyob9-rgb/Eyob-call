"""Load settings from the environment / .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "eyob_call.sqlite3"


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    openai_api_key: str | None
    openai_base_url: str
    openai_model: str
    default_timezone: str

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openai_api_key)


def load_settings() -> Settings:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or token.endswith("your_bot_token_here"):
        raise SystemExit(
            "Missing TELEGRAM_BOT_TOKEN. Copy .env.example to .env and paste "
            "the token from Telegram @BotFather."
        )
    key = os.getenv("OPENAI_API_KEY", "").strip() or None
    return Settings(
        telegram_token=token,
        openai_api_key=key,
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        default_timezone=os.getenv("DEFAULT_TIMEZONE", "Africa/Addis_Ababa").strip(),
    )
