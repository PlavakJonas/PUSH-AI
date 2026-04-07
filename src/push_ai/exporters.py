from __future__ import annotations

import csv
import io
import json
from typing import Any, Mapping


def export_metrics_json(metrics: Mapping[str, Any]) -> str:
    return json.dumps(metrics, indent=2, ensure_ascii=False)


def export_metrics_csv(metrics: Mapping[str, Any]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["section", "name", "value"])

    for strategy in metrics.get("strategies", []):
        writer.writerow(["strategy", strategy["strategy"], strategy["weight"]])
        writer.writerow(["strategy_hit_rate", strategy["strategy"], strategy["hit_rate"]])
        writer.writerow(["strategy_coverage", strategy["strategy"], strategy.get("avg_coverage", "")])

    for key, value in metrics.get("performance", {}).items():
        if isinstance(value, list):
            continue
        writer.writerow(["performance", key, value])

    for key, value in metrics.get("quality", {}).items():
        writer.writerow(["quality", key, value])

    latest = metrics.get("promotion", {}).get("latest")
    if latest:
        writer.writerow(["promotion", "decision", latest.get("decision")])
        writer.writerow(["promotion", "score", latest.get("score")])
        writer.writerow(["promotion", "mode", latest.get("selected_mode")])

    return output.getvalue()


def export_metrics_prometheus(metrics: Mapping[str, Any]) -> str:
    lines = [
        "# HELP push_ai_analysis_count Number of analyses executed.",
        "# TYPE push_ai_analysis_count gauge",
        f"push_ai_analysis_count {metrics.get('performance', {}).get('analysis_count', 0)}",
        "# HELP push_ai_average_processing_ms Average processing latency in milliseconds.",
        "# TYPE push_ai_average_processing_ms gauge",
        f"push_ai_average_processing_ms {metrics.get('performance', {}).get('average_processing_ms', 0.0)}",
        "# HELP push_ai_top_prediction_hit_rate Hit rate of the top recommendation.",
        "# TYPE push_ai_top_prediction_hit_rate gauge",
        f"push_ai_top_prediction_hit_rate {metrics.get('quality', {}).get('top_prediction_hit_rate', 0.0)}",
    ]

    latest = metrics.get("promotion", {}).get("latest")
    if latest:
        lines.extend(
            [
                "# HELP push_ai_promotion_score Latest promotion score.",
                "# TYPE push_ai_promotion_score gauge",
                f"push_ai_promotion_score {latest.get('score', 0.0)}",
            ]
        )

    for strategy in metrics.get("strategies", []):
        strategy_name = str(strategy["strategy"]).replace("-", "_")
        lines.append(
            f'push_ai_strategy_weight{{strategy="{strategy_name}"}} {strategy.get("weight", 0.0)}'
        )
        lines.append(
            f'push_ai_strategy_hit_rate{{strategy="{strategy_name}"}} {strategy.get("hit_rate", 0.0)}'
        )
    return "\n".join(lines) + "\n"
