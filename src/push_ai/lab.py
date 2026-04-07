from __future__ import annotations

from itertools import product
from tempfile import TemporaryDirectory
from typing import Any, Sequence

from .analytics import validate_numbers
from .engine import RouletteEngine
from .persistence import TableProfileStore


def run_laboratory(
    numbers: Sequence[int | str],
    *,
    variant: str = "european",
    burn_in: int = 12,
    thresholds: Sequence[float] = (0.45, 0.55, 0.65),
    confidence_caps: Sequence[float] = (0.88, 0.92),
    hybrid_modes: Sequence[bool] = (False, True),
    strategy_modes: Sequence[str] = ("all", "adaptive"),
) -> dict[str, Any]:
    validated = validate_numbers(numbers, variant=variant)
    if len(validated) <= burn_in:
        raise ValueError("Laboratory mode requires more spins than burn_in.")

    experiments: list[dict[str, Any]] = []
    for threshold, confidence_cap, hybrid_enabled, strategy_mode in product(
        thresholds,
        confidence_caps,
        hybrid_modes,
        strategy_modes,
    ):
        with TemporaryDirectory(prefix="push_ai_lab_") as temp_dir:
            engine = RouletteEngine(
                auto_persist=False,
                table_id="lab",
                variant=variant,
                store=TableProfileStore(temp_dir),
                max_confidence_cap=confidence_cap,
                hybrid_model_enabled=hybrid_enabled,
                strategy_selection_mode=strategy_mode,
            )
            engine.seed(validated[:burn_in], replace=True)

            rounds = 0
            hits = 0
            avg_coverage = 0.0
            for actual_number in validated[burn_in:]:
                report = engine.analyze_current(minimum_confidence=threshold)
                if report.recommendations:
                    top = report.recommendations[0]
                    hits += int(actual_number in top.members)
                    avg_coverage += top.coverage
                    rounds += 1
                engine.record_spin(actual_number)

        hit_rate = (hits / rounds) if rounds else 0.0
        average_coverage = (avg_coverage / rounds) if rounds else 0.0
        score = round((hit_rate * 0.7) + ((hit_rate - average_coverage) * 0.3), 4)
        experiments.append(
            {
                "threshold": round(float(threshold), 4),
                "confidence_cap": round(float(confidence_cap), 4),
                "hybrid_model_enabled": bool(hybrid_enabled),
                "strategy_selection_mode": strategy_mode,
                "rounds": rounds,
                "hit_rate": round(hit_rate, 4),
                "avg_coverage": round(average_coverage, 4),
                "edge_vs_coverage": round(hit_rate - average_coverage, 4),
                "score": score,
            }
        )

    experiments.sort(key=lambda item: item["score"], reverse=True)
    return {
        "engine": "PUSH AI",
        "variant": variant,
        "burn_in": burn_in,
        "experiments": experiments,
        "best": experiments[0] if experiments else None,
    }
