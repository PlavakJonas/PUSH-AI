from __future__ import annotations

from tempfile import TemporaryDirectory
from typing import Any, Sequence

from .analytics import validate_numbers
from .engine import RouletteEngine
from .persistence import TableProfileStore


def run_backtest(
    numbers: Sequence[int | str],
    *,
    burn_in: int = 12,
    minimum_confidence: float = 0.0,
    variant: str = "european",
) -> dict[str, Any]:
    validated = validate_numbers(numbers, variant=variant)
    if len(validated) <= burn_in:
        raise ValueError("Backtest requires more spins than the selected burn-in window.")

    with TemporaryDirectory(prefix="push_ai_backtest_") as temp_dir:
        engine = RouletteEngine(
            auto_persist=False,
            table_id="backtest",
            variant=variant,
            store=TableProfileStore(temp_dir),
        )
        engine.seed(validated[:burn_in], replace=True)

        strategy_metrics: dict[str, dict[str, float | int | str]] = {}

        for actual_number in validated[burn_in:]:
            report = engine.analyze_current(minimum_confidence=minimum_confidence)
            for recommendation in report.recommendations:
                metric = strategy_metrics.setdefault(
                    recommendation.strategy,
                    {
                        "strategy": recommendation.strategy,
                        "category": recommendation.category,
                        "rounds": 0,
                        "hits": 0,
                        "confidence_sum": 0.0,
                        "coverage_sum": 0.0,
                    },
                )
                metric["rounds"] += 1
                metric["hits"] += int(actual_number in recommendation.members)
                metric["confidence_sum"] += recommendation.weighted_score
                metric["coverage_sum"] += recommendation.coverage

            engine.record_spin(actual_number)

        summaries = []
        for metric in strategy_metrics.values():
            rounds = int(metric["rounds"])
            hits = int(metric["hits"])
            avg_confidence = (metric["confidence_sum"] / rounds) if rounds else 0.0
            avg_coverage = (metric["coverage_sum"] / rounds) if rounds else 0.0
            hit_rate = hits / rounds if rounds else 0.0
            summaries.append(
                {
                    "strategy": metric["strategy"],
                    "category": metric["category"],
                    "rounds": rounds,
                    "hits": hits,
                    "hit_rate": round(hit_rate, 4),
                    "avg_confidence": round(avg_confidence, 4),
                    "avg_coverage": round(avg_coverage, 4),
                    "edge_vs_coverage": round(hit_rate - avg_coverage, 4),
                }
            )

        summaries.sort(key=lambda item: (item["edge_vs_coverage"], item["hit_rate"]), reverse=True)
        total_rounds = len(validated) - burn_in

        return {
            "engine": "PUSH AI",
            "variant": variant,
            "burn_in": burn_in,
            "total_rounds": total_rounds,
            "history_size": len(validated),
            "strategies": summaries,
            "learning_state": engine.snapshot_state()["learning"],
        }
