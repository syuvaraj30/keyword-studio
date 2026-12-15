"""Step D: Deterministic validation of LLM output against raw provider/candidate data."""

from __future__ import annotations

from dataclasses import dataclass

from app.models import (
    CompetitionLevel,
    DataOrigin,
    KeywordOutputItem,
    LLMCluster,
    LLMClusterKeyword,
    LLMStrategyResponse,
    RawKeywordIdea,
    RecommendedChannel,
    SearchIntent,
)


@dataclass
class ValidationResult:
    validated_clusters: list[LLMCluster]
    validated_keywords: list[KeywordOutputItem]
    rejected_hallucinations: list[str]


def _resolve_data_origin(idea: RawKeywordIdea) -> DataOrigin:
    if idea.metrics_verified:
        return (
            DataOrigin.AI_EXPANDED_VERIFIED
            if idea.is_ai_expanded
            else DataOrigin.VERIFIED_PROVIDER
        )
    return DataOrigin.AI_ONLY_UNVERIFIED


def validate_and_ground_strategy(
    raw_ideas: list[RawKeywordIdea],
    llm_response: LLMStrategyResponse,
) -> ValidationResult:
    """
    Deterministically verify:
    1. Every keyword_text returned by the AI exists verbatim in raw_ideas.
       Reject hallucinated keywords and attach only real/authoritative metrics.
    2. Validate all enum values (search_intent, recommended_channel, competition_level).
    3. Explicitly tag data provenance (verified provider vs unverified AI-only).
    """
    authoritative_map: dict[str, RawKeywordIdea] = {
        idea.keyword_text: idea for idea in raw_ideas
    }

    validated_clusters: list[LLMCluster] = []
    validated_keywords: list[KeywordOutputItem] = []
    rejected_hallucinations: list[str] = []
    seen_output_keywords: set[str] = set()

    for cluster in llm_response.clusters:
        channel = RecommendedChannel(cluster.recommended_channel.value)
        valid_cluster_keywords: list[LLMClusterKeyword] = []

        for kw in cluster.keywords:
            auth_idea = authoritative_map.get(kw.keyword_text)
            if auth_idea is None:
                rejected_hallucinations.append(kw.keyword_text)
                continue

            intent = SearchIntent(kw.search_intent.value)
            comp_level = CompetitionLevel(auth_idea.competition_level.value)

            valid_cluster_keywords.append(
                LLMClusterKeyword(
                    keyword_text=auth_idea.keyword_text,
                    search_intent=intent,
                    priority_score=kw.priority_score,
                    is_selected=kw.is_selected,
                    rationale=kw.rationale,
                )
            )

            if auth_idea.keyword_text not in seen_output_keywords:
                seen_output_keywords.add(auth_idea.keyword_text)
                validated_keywords.append(
                    KeywordOutputItem(
                        keyword_text=auth_idea.keyword_text,
                        avg_monthly_searches=auth_idea.avg_monthly_searches,
                        volume_min=auth_idea.volume_min,
                        volume_max=auth_idea.volume_max,
                        competition_level=comp_level,
                        competition_index=auth_idea.competition_index,
                        keyword_difficulty=auth_idea.keyword_difficulty,
                        low_top_of_page_bid_micros=auth_idea.low_top_of_page_bid_micros,
                        high_top_of_page_bid_micros=auth_idea.high_top_of_page_bid_micros,
                        cpc_low=auth_idea.cpc_low,
                        cpc_high=auth_idea.cpc_high,
                        cpc_avg=auth_idea.cpc_avg,
                        monthly_searches=auth_idea.monthly_searches,
                        close_variants=auth_idea.close_variants,
                        search_intent=intent,
                        priority_score=kw.priority_score,
                        is_selected=kw.is_selected,
                        cluster_name=cluster.cluster_name,
                        recommended_channel=channel,
                        rationale=kw.rationale,
                        data_origin=_resolve_data_origin(auth_idea),
                        metrics_provider=auth_idea.metrics_provider,
                        metrics_verified=auth_idea.metrics_verified,
                    )
                )

        if valid_cluster_keywords:
            validated_clusters.append(
                LLMCluster(
                    cluster_name=cluster.cluster_name,
                    recommended_channel=channel,
                    keywords=valid_cluster_keywords,
                )
            )

    return ValidationResult(
        validated_clusters=validated_clusters,
        validated_keywords=validated_keywords,
        rejected_hallucinations=rejected_hallucinations,
    )
