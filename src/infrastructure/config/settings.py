"""Configuration management for dcmaidbot.

Centralized configuration handling with environment variable support
and validation for all bounded contexts.
"""

import os
from typing import Union

from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class Settings:
    """Application settings with environment variable support."""

    # Database Configuration
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./dcmaidbot.db")

    # Telegram Configuration
    # Support both TG_TOKEN (new) and BOT_TOKEN (legacy)
    TG_TOKEN: Union[str, None] = os.getenv("TG_TOKEN") or os.getenv("BOT_TOKEN")
    TG_ADMIN_IDS: str = os.getenv("TG_ADMIN_IDS") or os.getenv("ADMIN_IDS") or ""

    # Legacy support (mapped to TG_*)
    BOT_TOKEN: Union[str, None] = TG_TOKEN  # Alias for TG_TOKEN
    ADMIN_IDS: str = TG_ADMIN_IDS  # Alias for TG_ADMIN_IDS

    # Discord Configuration
    DISCORD_TOKEN: Union[str, None] = os.getenv("DISCORD_TOKEN") or os.getenv(
        "DISCORD_BOT_TOKEN"
    )

    # API Configuration
    API_HOST: str = os.getenv("HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("PORT", "8000"))
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "/webhook")
    BASE_URL: Union[str, None] = os.getenv("BASE_URL")
    MASTER_API_KEY: str = os.getenv("MASTER_API_KEY", "")

    # Redis Configuration
    REDIS_URL: Union[str, None] = os.getenv("REDIS_URL")

    # OpenAI Configuration
    OPENAI_API_KEY: Union[str, None] = os.getenv("OPENAI_API_KEY")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    # Observability
    METRICS_PORT: Union[int, None] = (
        int(os.getenv("METRICS_PORT", "9090")) if os.getenv("METRICS_PORT") else None
    )
    LANGCHAIN_API_KEY: Union[str, None] = os.getenv("LANGCHAIN_API_KEY")

    # Search Configuration
    DUCKDUCKGO_API_KEY: Union[str, None] = os.getenv("DUCKDUCKGO_API_KEY")

    # Application Mode
    def get_mode(self) -> str:
        """Determine application mode based on configuration."""
        if self.BOT_TOKEN:
            if self.BASE_URL:
                return "production_webhook"
            return "development_webhook"
        return "api_only"

    # Admin Validation
    @property
    def admin_id_list(self) -> list[int]:
        """Get list of admin IDs."""
        if not self.ADMIN_IDS:
            return []
        return [int(id.strip()) for id in self.ADMIN_IDS.split(",") if id.strip()]

    # Database Validation
    def is_sqlite(self) -> bool:
        """Check if using SQLite database."""
        return self.DATABASE_URL.startswith("sqlite")

    def is_postgresql(self) -> bool:
        """Check if using PostgreSQL database."""
        return self.DATABASE_URL.startswith("postgresql")

    # Feature Flags
    def has_discord(self) -> bool:
        """Check if Discord integration is enabled."""
        return bool(self.DISCORD_TOKEN)

    def has_redis(self) -> bool:
        """Check if Redis is enabled."""
        return bool(self.REDIS_URL)

    def has_metrics(self) -> bool:
        """Check if metrics collection is enabled."""
        return bool(self.METRICS_PORT)


# Global settings instance
settings = Settings()
