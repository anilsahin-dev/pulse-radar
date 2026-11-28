from __future__ import annotations

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    telegram_bot_token: str = ""
    allowed_chat_ids: str = ""
    db_path: str = "/data/bot.db"
    tz: str = "UTC"
    default_language: str = "en"
    enable_bist: bool = False
    health_port: int = 8080

    crypto_scan_seconds: int = 60
    traditional_scan_seconds: int = 300
    default_cooldown_minutes: int = 30
    dead_symbol_threshold: int = 5
    cache_ttl_seconds: int = 25

    @property
    def allowed_chat_id_set(self) -> set[int]:
        ids: set[int] = set()
        for part in self.allowed_chat_ids.split(","):
            part = part.strip()
            if part and part.lstrip("-").isdigit():
                ids.add(int(part))
        return ids

    @field_validator("crypto_scan_seconds", "traditional_scan_seconds")
    @classmethod
    def _positive_interval(cls, v: int) -> int:
        return max(15, v)
