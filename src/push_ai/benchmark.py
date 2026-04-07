from __future__ import annotations

from statistics import quantiles
from time import perf_counter
from typing import Any, Sequence

from .analytics import build_statistics, validate_numbers
from .engine import RouletteEngine
from .persistence import create_profile_store


def _summarize(samples: list[float]) -> dict[str, float]:
    if not samples:
        return {
            "average_ms": 0.0,
            "max_ms": 0.0,
            "p95_ms": 0.0,
        }
    average = sum(samples) / len(samples)
    maximum = max(samples)
    if len(samples) >= 2:
        p95 = quantiles(samples, n=20, method="inclusive")[-1]
    else:
        p95 = samples[0]
    return {
        "average_ms": round(average, 4),
        "max_ms": round(maximum, 4),
        "p95_ms": round(p95, 4),
    }


def run_latency_benchmark(
    numbers: Sequence[int | str],
    *,
    variant: str = "european",
    repeats: int = 20,
) -> dict[str, Any]:
    validated = validate_numbers(numbers, variant=variant)
    engine = RouletteEngine(auto_persist=False, store=create_profile_store("json"), variant=variant, table_id="benchmark")
    history = tuple(validated[-64:])
    statistics = build_statistics(history, variant=variant)

    total_samples: list[float] = []
    strategy_samples: dict[str, list[float]] = {}

    for _ in range(max(repeats, 1)):
        total_started = perf_counter()
        for strategy in engine.strategies:
            started = perf_counter()
            strategy.analyze(history, statistics, engine.weights[strategy.name])
            elapsed_ms = (perf_counter() - started) * 1000
            strategy_samples.setdefault(strategy.name, []).append(elapsed_ms)
        total_samples.append((perf_counter() - total_started) * 1000)

    return {
        "engine": "PUSH AI",
        "variant": variant,
        "history_size": len(history),
        "repeats": max(repeats, 1),
        "total": _summarize(total_samples),
        "strategies": [
            {
                "strategy": strategy_name,
                **_summarize(samples),
            }
            for strategy_name, samples in sorted(strategy_samples.items())
        ],
    }
