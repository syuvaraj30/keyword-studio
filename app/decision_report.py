"""Grounded Organic SEO vs Paid Search (PPC) Decision-Making Report builder."""

from __future__ import annotations

from collections import defaultdict

from app.models import (
    DecisionBucketSummary,
    DecisionClusterRecommendation,
    DecisionReportOutput,
    KeywordOutputItem,
    KeywordSearchOutput,
    RecommendedChannel,
)


def _summarize_bucket(
    *,
    label: str,
    focus: str,
    timeline: str,
    keywords: list[KeywordOutputItem],
) -> DecisionBucketSummary:
    count = len(keywords)
    avg_priority = (
        round(sum(k.priority_score for k in keywords) / count)
        if count > 0
        else 0
    )
    verified_vols = [
        k.avg_monthly_searches
        for k in keywords
        if k.metrics_verified and k.avg_monthly_searches is not None
    ]
    verified_cpcs = [
        k.cpc_avg
        for k in keywords
        if k.metrics_verified and k.cpc_avg is not None
    ]
    top_kws = [
        k.keyword_text
        for k in sorted(keywords, key=lambda x: x.priority_score, reverse=True)[:6]
    ]
    return DecisionBucketSummary(
        bucket_name=label,
        focus=focus,
        recommended_timeline=timeline,
        keyword_count=count,
        avg_priority_score=avg_priority,
        verified_monthly_volume=sum(verified_vols) if verified_vols else None,
        avg_verified_cpc=(
            round(sum(verified_cpcs) / len(verified_cpcs), 2)
            if verified_cpcs
            else None
        ),
        top_keywords=top_kws,
    )


def build_decision_report(run: KeywordSearchOutput) -> DecisionReportOutput:
    """Build a structured Organic vs Paid Decision-Making Report from a Stage 1 run."""
    all_kws = run.keywords
    total = len(all_kws)

    organic_service_kws = [
        k for k in all_kws if k.recommended_channel == RecommendedChannel.SEO_SERVICE_PAGE
    ]
    organic_blog_kws = [
        k for k in all_kws if k.recommended_channel == RecommendedChannel.SEO_BLOG
    ]
    paid_only_kws = [
        k for k in all_kws if k.recommended_channel == RecommendedChannel.GOOGLE_ADS
    ]
    both_kws = [
        k for k in all_kws if k.recommended_channel == RecommendedChannel.BOTH
    ]

    organic_total = len(organic_service_kws) + len(organic_blog_kws) + len(both_kws)
    paid_total = len(paid_only_kws) + len(both_kws)

    buckets = [
        _summarize_bucket(
            label="Organic Service Pages (SEO)",
            focus="High-intent commercial service or category pages that build compounding free traffic.",
            timeline="Medium to long term (3-6 months to rank and compound)",
            keywords=organic_service_kws,
        ),
        _summarize_bucket(
            label="Dual Capture (SEO + Paid Ads)",
            focus="Core revenue keywords strong enough to run Google Ads now while building SEO pages.",
            timeline="Immediate via Paid Ads + Long-term via Organic SEO",
            keywords=both_kws,
        ),
        _summarize_bucket(
            label="Paid Search Only (Google Ads)",
            focus="Bottom-funnel or urgent buyer queries best captured with targeted ad landing pages.",
            timeline="Immediate lead generation (Day 1 upon campaign launch)",
            keywords=paid_only_kws,
        ),
        _summarize_bucket(
            label="Organic Content & Blog (SEO)",
            focus="Informational questions, pricing guides, and comparisons that feed top-of-funnel trust.",
            timeline="Gradual organic authority growth (2-5 months)",
            keywords=organic_blog_kws,
        ),
    ]

    by_cluster: dict[str, list[KeywordOutputItem]] = defaultdict(list)
    for kw in all_kws:
        by_cluster[kw.cluster_name].append(kw)

    cluster_recommendations: list[DecisionClusterRecommendation] = []
    for cluster in run.clusters:
        ckws = by_cluster.get(cluster.cluster_name, [])
        ch = cluster.recommended_channel
        if ch == RecommendedChannel.GOOGLE_ADS:
            verdict = "Run Paid Search First"
            landing = "Dedicated Conversion Landing Page"
            action = "Launch exact/phrase-match search ads for fast lead capture; avoid waiting on SEO alone."
        elif ch == RecommendedChannel.BOTH:
            verdict = "Dual Capture (Organic + Paid)"
            landing = "Service / Category Page + Paid Ad Variant"
            action = "Bid on highest-intent phrases for immediate leads while publishing optimized organic pages."
        elif ch == RecommendedChannel.SEO_BLOG:
            verdict = "Organic Blog / Guide Funnel"
            landing = "Blog Article & FAQ Guide"
            action = "Answer buyer cost, timeline, and comparison questions organically; skip paid clicks."
        else:
            verdict = "Focus Organic SEO"
            landing = "Dedicated Service / Category Page"
            action = "Target with a structured local landing page and internal links for compounding organic leads."

        verified_vols = [
            k.avg_monthly_searches
            for k in ckws
            if k.metrics_verified and k.avg_monthly_searches is not None
        ]
        verified_cpcs = [
            k.cpc_avg
            for k in ckws
            if k.metrics_verified and k.cpc_avg is not None
        ]
        avg_prio = (
            round(sum(k.priority_score for k in ckws) / len(ckws))
            if ckws
            else 50
        )
        top_cluster_kws = [
            k.keyword_text
            for k in sorted(ckws, key=lambda x: x.priority_score, reverse=True)[:4]
        ]

        cluster_recommendations.append(
            DecisionClusterRecommendation(
                cluster_name=cluster.cluster_name,
                recommended_channel=ch,
                verdict=verdict,
                keyword_count=len(ckws),
                avg_priority_score=avg_prio,
                verified_monthly_volume=sum(verified_vols) if verified_vols else None,
                avg_verified_cpc=(
                    round(sum(verified_cpcs) / len(verified_cpcs), 2)
                    if verified_cpcs
                    else None
                ),
                landing_page_type=landing,
                recommended_action=action,
                top_keywords=top_cluster_kws,
            )
        )

    if paid_only_kws or both_kws:
        primary_split_advice = (
            f"Use a hybrid split for {run.business_name} in {run.localization.city_region}: "
            f"allocate initial ad budget to the {len(paid_only_kws) + len(both_kws)} Paid/Both keywords "
            f"for immediate leads, while publishing {len(organic_service_kws) + len(both_kws)} service-page targets "
            f"and {len(organic_blog_kws)} blog topics so organic traffic reduces paid dependency over time."
        )
    else:
        primary_split_advice = (
            f"Focus primarily on Organic SEO for {run.business_name} in {run.localization.city_region}: "
            f"build dedicated pages for {len(organic_service_kws)} core service keywords and supporting blog content."
        )

    action_rules = [
        f"Organic SEO Candidates ({organic_total}/{total} keywords): Build dedicated Service/Shop and Blog pages first—organic clicks cost zero per click once ranked.",
        f"Paid Search Candidates ({paid_total}/{total} keywords): Use Google Ads only for high commercial/transactional keywords where immediate leads justify CPC.",
        "Dual-Channel (`BOTH`) Keywords: Bid on these in Paid Search during months 1-3 until your Organic SEO landing page reaches page 1, then reduce ad spend.",
        "Informational (`SEO_BLOG`) & People-Also-Ask Topics: Keep out of Paid Search campaigns to avoid wasted ad spend; convert them into FAQ blocks and Blog articles.",
    ]
    if not run.metadata.metrics_verified:
        action_rules.append(
            "Metrics Note: No paid keyword volume/CPC provider (DataForSEO or Keywords Everywhere) was active for this run. Rankings use AI intent and priority scores; connect a verified provider before setting exact PPC budgets."
        )

    return DecisionReportOutput(
        run_id=run.metadata.run_id,
        business_name=run.business_name,
        city_region=run.localization.city_region,
        country_code=run.localization.country_code,
        metrics_verified=run.metadata.metrics_verified,
        metrics_provider=run.metadata.metrics_provider,
        total_keywords=total,
        organic_keyword_count=organic_total,
        paid_keyword_count=paid_total,
        dual_channel_count=len(both_kws),
        blog_keyword_count=len(organic_blog_kws),
        executive_summary=primary_split_advice,
        buckets=buckets,
        cluster_recommendations=cluster_recommendations,
        decision_rules=action_rules,
    )
