"""Configuration settings for the Keyword Searcher application."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Gemini API configuration (official google-genai SDK)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_expansion_model: str = "gemini-3.5-flash-lite"
    gemini_website_model: str = "gemini-4-hydrogen"
    gemini_fallback_models: list[str] = [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
        "gemini-4-hydrogen",
    ]
    gemini_use_url_context: bool = True

    # Metrics provider configuration
    metrics_provider: Literal["auto", "dataforseo", "keywords_everywhere", "none"] = "auto"
    dataforseo_login: str = ""
    dataforseo_password: str = ""
    dataforseo_base_url: str = "https://api.dataforseo.com/v3"
    keywords_everywhere_api_key: str = ""
    keywords_everywhere_base_url: str = "https://api.keywordseverywhere.com/v1"
    keywords_everywhere_currency: str = "USD"

    # Google SERP (People Also Ask & People Also Search For) configuration
    serp_provider: Literal["auto", "serper", "serpapi", "dataforseo", "none"] = "auto"
    serper_api_key: str = ""
    serper_base_url: str = "https://google.serper.dev"
    serpapi_api_key: str = ""
    serpapi_base_url: str = "https://serpapi.com"
    serp_max_seed_queries: int = 3

    # Legacy / optional Google Ads settings (preserved for compatibility)
    google_ads_api_version: str = "v26"
    google_ads_base_url: str = "https://googleads.googleapis.com/v26"
    google_ads_oauth_scope: str = "https://www.googleapis.com/auth/adwords"

    # Pipeline limits & retries
    default_page_size: int = Field(default=1000, ge=1, le=10000)
    max_seed_keywords: int = 20
    max_ai_expanded_keywords: int = 80
    max_geo_targets: int = 10
    min_top_keywords: int = 100
    max_top_keywords: int = 300
    default_top_keywords: int = 200
    max_retries_429: int = 4
    base_backoff_seconds: float = 1.0
    request_timeout_seconds: float = 45.0

    # Legacy OpenAI-compatible fields kept for compatibility
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gemini-4-hydrogen"

    # Persistence & Caching
    database_url: str = str(BASE_DIR / "data" / "keyword_research.db")
    cache_ttl_hours: int = 168
    cors_origins: str = "*"
    app_access_key: str = ""

    def resolve_metrics_provider(self) -> str:
        """Select active verified metrics provider or 'none' if unconfigured."""
        if self.metrics_provider == "none":
            return "none"
        if self.metrics_provider == "dataforseo":
            return "dataforseo" if (self.dataforseo_login and self.dataforseo_password) else "none"
        if self.metrics_provider == "keywords_everywhere":
            return "keywords_everywhere" if self.keywords_everywhere_api_key else "none"
        # auto mode
        if self.dataforseo_login and self.dataforseo_password:
            return "dataforseo"
        if self.keywords_everywhere_api_key:
            return "keywords_everywhere"
        return "none"

    def resolve_serp_provider(self) -> str:
        """Select active live Google SERP provider for PAA/PASF or 'none'."""
        if self.serp_provider == "none":
            return "none"
        if self.serp_provider == "serper":
            return "serper" if self.serper_api_key else "none"
        if self.serp_provider == "serpapi":
            return "serpapi" if self.serpapi_api_key else "none"
        if self.serp_provider == "dataforseo":
            return "dataforseo" if (self.dataforseo_login and self.dataforseo_password) else "none"
        # auto mode
        if self.serper_api_key:
            return "serper"
        if self.serpapi_api_key:
            return "serpapi"
        if self.dataforseo_login and self.dataforseo_password:
            return "dataforseo"
        return "none"
