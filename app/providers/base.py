"""Base protocol, result types, and deduplication for keyword metrics providers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.models import RawKeywordIdea


@dataclass
class ProviderResult:
    ideas: list[RawKeywordIdea]
    provider_name: str
    verified: bool
    warnings: list[str] = field(default_factory=list)


class KeywordMetricsProvider(Protocol):
    """Protocol for verified or unverified keyword metrics providers."""

    provider_name: str

    async def fetch_keyword_metrics(
        self,
        keywords: list[str],
        country_code: str,
        language_code: str,
        include_related: bool = True,
    ) -> ProviderResult: ...


def deduplicate_and_select_top(
    ideas: list[RawKeywordIdea], top_n: int = 200
) -> list[RawKeywordIdea]:
    """
    Deduplicate keyword ideas (case-insensitive, normalized whitespace) and
    select the top N keywords ranked by verified volume descending, then competition/AI order.
    """
    deduped: dict[str, RawKeywordIdea] = {}
    for idea in ideas:
        norm_key = " ".join(idea.keyword_text.lower().split())
        if not norm_key:
            continue
        existing = deduped.get(norm_key)
        if existing is None:
            deduped[norm_key] = idea
        else:
            existing_vol = existing.avg_monthly_searches if existing.avg_monthly_searches is not None else -1
            new_vol = idea.avg_monthly_searches if idea.avg_monthly_searches is not None else -1
            if (idea.metrics_verified and not existing.metrics_verified) or (new_vol > existing_vol):
                deduped[norm_key] = idea

    sorted_ideas = sorted(
        deduped.values(),
        key=lambda x: (
            1 if x.metrics_verified else 0,
            x.avg_monthly_searches if x.avg_monthly_searches is not None else -1,
            x.competition_index if x.competition_index is not None else -1,
        ),
        reverse=True,
    )
    return sorted_ideas[:top_n]
