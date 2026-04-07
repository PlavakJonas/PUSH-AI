from __future__ import annotations

import random
from tempfile import TemporaryDirectory
from typing import Any, Sequence

from .analytics import validate_numbers
from .constants import get_layout
from .engine import RouletteEngine
from .persistence import TableProfileStore


def run_strategy_simulator(
    numbers: Sequence[int | str],
    *,
    burn_in: int = 12,
    minimum_confidence: float = 0.0,
    variant: str = "european",
    random_trials: int = 32,
    random_seed: int = 11,
) -> dict[str, Any]:
    validated = validate_numbers(numbers, variant=variant)
    if len(validated) <= burn_in:
        raise ValueError("Simulator requires more spins than the selected burn-in window.")

    layout = get_layout(variant)
    rng = random.Random(random_seed)
    strategy_metrics: dict[str, dict[str, float | int | str]] = {}
    top_metrics = {
        "rounds": 0,
        "hits": 0,
        "baseline_hits": 0.0,
    }

    with TemporaryDirectory(prefix="push_ai_simulator_") as temp_dir:
        engine = RouletteEngine(
            auto_persist=False,
            table_id="simulator",
            variant=variant,
            store=TableProfileStore(temp_dir),
        )
        engine.seed(validated[:burn_in], replace=True)

        for actual_number in validated[burn_in:]:
            report = engine.analyze_current(minimum_confidence=minimum_confidence)
            for rank, recommendation in enumerate(report.recommendations):
                metric = strategy_metrics.setdefault(
                    recommendation.strategy,
                    {
                        "strategy": recommendation.strategy,
                        "category": recommendation.category,
                        "rounds": 0,
                        "hits": 0,
                        "baseline_hits": 0.0,
                        "coverage_sum": 0.0,
                    },
                )
                metric["rounds"] += 1
                metric["hits"] += int(actual_number in recommendation.members)
                metric["coverage_sum"] += recommendation.coverage

                baseline_hits = 0.0
                member_count = len(recommendation.members)
                for _ in range(max(random_trials, 1)):
                    picked = set(rng.sample(list(layout.all_numbers), member_count))
                    baseline_hits += 1.0 if actual_number in picked else 0.0
                metric["baseline_hits"] += baseline_hits / max(random_trials, 1)

                if rank == 0:
                    top_metrics["rounds"] += 1
                    top_metrics["hits"] += int(actual_number in recommendation.members)
                    top_metrics["baseline_hits"] += baseline_hits / max(random_trials, 1)

            engine.record_spin(actual_number)

    strategies = []
    for metric in strategy_metrics.values():
        rounds = int(metric["rounds"])
        hits = int(metric["hits"])
        baseline_hits = float(metric["baseline_hits"])
        avg_coverage = float(metric["coverage_sum"]) / rounds if rounds else 0.0
        hit_rate = hits / rounds if rounds else 0.0
        random_hit_rate = baseline_hits / rounds if rounds else 0.0
        strategies.append(
            {
                "strategy": metric["strategy"],
                "category": metric["category"],
                "rounds": rounds,
                "hit_rate": round(hit_rate, 4),
                "random_baseline_hit_rate": round(random_hit_rate, 4),
                "uplift_vs_random": round(hit_rate - random_hit_rate, 4),
                "avg_coverage": round(avg_coverage, 4),
            }
        )

    strategies.sort(key=lambda item: (item["uplift_vs_random"], item["hit_rate"]), reverse=True)
    top_rounds = int(top_metrics["rounds"])
    top_hit_rate = (int(top_metrics["hits"]) / top_rounds) if top_rounds else 0.0
    top_random_hit_rate = (float(top_metrics["baseline_hits"]) / top_rounds) if top_rounds else 0.0

    return {
        "engine": "PUSH AI",
        "variant": variant,
        "burn_in": burn_in,
        "history_size": len(validated),
        "random_trials": max(random_trials, 1),
        "strategies": strategies,
        "top_recommendation": {
            "rounds": top_rounds,
            "hit_rate": round(top_hit_rate, 4),
            "random_baseline_hit_rate": round(top_random_hit_rate, 4),
            "uplift_vs_random": round(top_hit_rate - top_random_hit_rate, 4),
        },
    }
