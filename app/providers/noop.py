"""Unverified fallback provider when no paid metrics API is configured."""

from __future__ import annotations

from app.localization import primary_language_subtag
from app.models import CompetitionLevel, RawKeywordIdea
from app.providers.base import ProviderResult


class NoMetricsProvider:
    """Returns candidate keywords with explicit unverified/null metrics."""

    provider_name = "none"

    async def fetch_keyword_metrics(
        self,
        keywords: list[str],
        country_code: str,
        language_code: str,
        include_related: bool = True,
    ) -> ProviderResult:
        _ = (country_code, primary_language_subtag(language_code), include_related)
        ideas: list[RawKeywordIdea] = []
        seen: set[str] = set()
        for kw in keywords:
            cleaned = " ".join(kw.split())
            norm = cleaned.lower()
            if not cleaned or norm in seen:
                continue
            seen.add(norm)
            ideas.append(
                RawKeywordIdea(
                    keyword_text=cleaned,
                    avg_monthly_searches=None,
                    competition_level=CompetitionLevel.UNSPECIFIED,
                    competition_index=None,
                    keyword_difficulty=None,
                    cpc_low=None,
                    cpc_high=None,
                    cpc_avg=None,
                    metrics_provider=None,
                    metrics_verified=False,
                    is_ai_expanded=True,
                )
            )

        return ProviderResult(
            ideas=ideas,
            provider_name="none",
            verified=False,
            warnings=[
                "No verified metrics provider configured (DataForSEO or Keywords Everywhere). "
                "Search volume, CPC, and competition are intentionally left empty—never invented."
            ],
        )
