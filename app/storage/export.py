"""Export helpers for keyword research runs (CSV & JSON)."""

from __future__ import annotations

import csv
import io

from app.models import KeywordSearchOutput


def export_run_csv(output: KeywordSearchOutput) -> str:
    """Serialize a KeywordSearchOutput into a UTF-8 BOM CSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "keyword_text",
            "cluster_name",
            "search_intent",
            "recommended_channel",
            "priority_score",
            "is_selected",
            "avg_monthly_searches",
            "volume_min",
            "volume_max",
            "cpc_avg",
            "cpc_low",
            "cpc_high",
            "competition_level",
            "competition_index",
            "keyword_difficulty",
            "metrics_verified",
            "metrics_provider",
            "data_origin",
            "rationale",
        ]
    )
    for kw in output.keywords:
        writer.writerow(
            [
                kw.keyword_text,
                kw.cluster_name,
                kw.search_intent.value,
                kw.recommended_channel.value,
                kw.priority_score,
                kw.is_selected,
                kw.avg_monthly_searches if kw.avg_monthly_searches is not None else "",
                kw.volume_min if kw.volume_min is not None else "",
                kw.volume_max if kw.volume_max is not None else "",
                f"{kw.cpc_avg:.2f}" if kw.cpc_avg is not None else "",
                f"{kw.cpc_low:.2f}" if kw.cpc_low is not None else "",
                f"{kw.cpc_high:.2f}" if kw.cpc_high is not None else "",
                kw.competition_level.value,
                kw.competition_index if kw.competition_index is not None else "",
                kw.keyword_difficulty if kw.keyword_difficulty is not None else "",
                kw.metrics_verified,
                kw.metrics_provider or "",
                kw.data_origin.value,
                kw.rationale or "",
            ]
        )
    return "\ufeff" + buf.getvalue()


def export_run_json(output: KeywordSearchOutput) -> str:
    """Serialize a KeywordSearchOutput into pretty-printed JSON."""
    return output.model_dump_json(indent=2)
