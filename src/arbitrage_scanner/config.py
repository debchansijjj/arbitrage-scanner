"""Centralised settings loaded from environment / .env file.

Uses pydantic-settings so configuration can be overridden via env vars,
``.env`` file or programmatic ``Settings(...)`` instantiation.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application-wide configuration."""

    model_config = SettingsConfigDict(
        env_prefix="ARB_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Storage ---
    database_url: str = Field(
        default="sqlite+aiosqlite:///./arbitrage.db",
        description="SQLAlchemy async DSN.",
    )

    # --- Polymarket ---
    polymarket_rest_url: str = "https://clob.polymarket.com"
    polymarket_ws_url: str = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
    polymarket_enabled: bool = True

    # --- Kalshi ---
    kalshi_rest_url: str = "https://api.elections.kalshi.com/trade-api/v2"
    kalshi_api_key_id: str = ""
    kalshi_private_key_path: str = ""
    kalshi_enabled: bool = True

    # --- Manifold ---
    manifold_rest_url: str = "https://api.manifold.markets/v0"
    manifold_api_key: str = ""
    manifold_enabled: bool = True

    # --- Matching ---
    match_fuzzy_threshold: int = 80
    match_semantic_threshold: float = 0.72
    match_min_liquidity_usd: float = 50.0
    sentence_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # --- Arbitrage ---
    min_edge_bps: int = 50  # 50 basis points = 0.5%
    max_slippage_bps: int = 100
    fee_bps_default: int = 200

    # --- Backend ---
    backend_host: str = "127.0.0.1"
    backend_port: int = 8765

    # --- Telegram ---
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_enabled: bool = False

    # --- Logging ---
    log_level: str = "INFO"
    log_file: str = "logs/arbitrage.log"

    # --- Misc ---
    poll_interval_seconds: float = 30.0
    semantic_matching_enabled: bool = True

    @property
    def log_file_path(self) -> Path:
        return Path(self.log_file).expanduser().resolve()


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor."""
    return Settings()
