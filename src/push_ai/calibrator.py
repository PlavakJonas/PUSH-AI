from __future__ import annotations

from statistics import quantiles
from tempfile import TemporaryDirectory
from typing import Any, Mapping, Sequence

from .analytics import clamp, validate_numbers
from .engine import RouletteEngine
from .persistence import JsonTableProfileStore


def _safe_divide(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _scaled_delta(value: float, *, floor: float, ceiling: float) -> float:
    if ceiling <= floor:
        return 0.0
    return clamp((value - floor) / (ceiling - floor), 0.0, 1.0)


def _recommend_validation_mode(
    history_size: int,
    *,
    burn_in: int,
    holdout_ratio: float,
    walk_forward_window: int,
) -> dict[str, Any]:
    recommended_holdout_min_history = max(burn_in + 8, 18)
    recommended_walk_forward_min_history = max(burn_in + (walk_forward_window * 3), 36)

    if history_size >= recommended_walk_forward_min_history:
        return {
            "selected_mode": "walk_forward",
            "reason": (
                "History is long enough to support multiple train-then-validate folds, "
                "which gives the strongest robustness signal."
            ),
            "recommended_holdout_min_history": recommended_holdout_min_history,
            "recommended_walk_forward_min_history": recommended_walk_forward_min_history,
            "holdout_ratio": holdout_ratio,
            "walk_forward_window": walk_forward_window,
        }

    if history_size >= recommended_holdout_min_history:
        return {
            "selected_mode": "holdout",
            "reason": (
                "History is large enough for an untouched future segment, but still shorter "
                "than the preferred walk-forward threshold."
            ),
            "recommended_holdout_min_history": recommended_holdout_min_history,
            "recommended_walk_forward_min_history": recommended_walk_forward_min_history,
            "holdout_ratio": holdout_ratio,
            "walk_forward_window": walk_forward_window,
        }

    return {
        "selected_mode": "replay",
        "reason": (
            "History is still short, so replay preserves more data for tuning until more spins "
            "accumulate for stronger out-of-sample checks."
        ),
        "recommended_holdout_min_history": recommended_holdout_min_history,
        "recommended_walk_forward_min_history": recommended_walk_forward_min_history,
        "holdout_ratio": holdout_ratio,
        "walk_forward_window": walk_forward_window,
    }


def _build_mode_selection(
    requested_mode: str,
    selected_mode: str,
    *,
    history_size: int,
    burn_in: int,
    holdout_ratio: float,
    walk_forward_window: int,
) -> dict[str, Any]:
    recommendation = _recommend_validation_mode(
        history_size,
        burn_in=burn_in,
        holdout_ratio=holdout_ratio,
        walk_forward_window=walk_forward_window,
    )
    if requested_mode == "auto":
        reason = recommendation["reason"]
    else:
        reason = (
            f"Caller explicitly requested {selected_mode}. "
            f"Size-based recommendation for this history would be {recommendation['selected_mode']}."
        )

    return {
        "automatic": requested_mode == "auto",
        "requested_mode": requested_mode,
        "selected_mode": selected_mode,
        "recommended_mode": recommendation["selected_mode"],
        "history_size": history_size,
        "recommended_holdout_min_history": recommendation["recommended_holdout_min_history"],
        "recommended_walk_forward_min_history": recommendation["recommended_walk_forward_min_history"],
        "holdout_ratio": holdout_ratio,
        "walk_forward_window": walk_forward_window,
        "reason": reason,
    }


def _summarize_processing(processing_times: list[float]) -> dict[str, float]:
    if not processing_times:
        return {
            "average_processing_ms": 0.0,
            "max_processing_ms": 0.0,
            "p95_processing_ms": 0.0,
        }

    average = sum(processing_times) / len(processing_times)
    maximum = max(processing_times)
    if len(processing_times) >= 2:
        p95 = quantiles(processing_times, n=20, method="inclusive")[-1]
    else:
        p95 = processing_times[0]

    return {
        "average_processing_ms": round(average, 4),
        "max_processing_ms": round(maximum, 4),
        "p95_processing_ms": round(p95, 4),
    }


def _new_metric(strategy: str, category: str) -> dict[str, Any]:
    return {
        "strategy": strategy,
        "category": category,
        "rounds": 0,
        "hits": 0,
        "confidence_sum": 0.0,
        "coverage_sum": 0.0,
        "top_selected_count": 0,
        "top_hits": 0,
        "top_confidence_sum": 0.0,
        "top_coverage_sum": 0.0,
        "weight_sum": 0.0,
        "weight_observations": 0,
    }


def _update_metric(metric: dict[str, Any], *, hit: int, confidence: float, coverage: float, weight: float, rank: int) -> None:
    metric["rounds"] += 1
    metric["hits"] += hit
    metric["confidence_sum"] += confidence
    metric["coverage_sum"] += coverage
    metric["weight_sum"] += weight
    metric["weight_observations"] += 1

    if rank == 0:
        metric["top_selected_count"] += 1
        metric["top_hits"] += hit
        metric["top_confidence_sum"] += confidence
        metric["top_coverage_sum"] += coverage


def _summarize_metric(metric: Mapping[str, Any]) -> dict[str, Any]:
    rounds = int(metric["rounds"])
    hits = int(metric["hits"])
    top_selected_count = int(metric["top_selected_count"])
    top_hits = int(metric["top_hits"])
    hit_rate = _safe_divide(hits, rounds)
    avg_confidence = _safe_divide(metric["confidence_sum"], rounds)
    avg_coverage = _safe_divide(metric["coverage_sum"], rounds)
    top_hit_rate = _safe_divide(top_hits, top_selected_count)
    top_avg_confidence = _safe_divide(metric["top_confidence_sum"], top_selected_count)
    top_avg_coverage = _safe_divide(metric["top_coverage_sum"], top_selected_count)
    weight_used = _safe_divide(metric["weight_sum"], metric["weight_observations"])

    return {
        "strategy": metric["strategy"],
        "category": metric["category"],
        "rounds": rounds,
        "hits": hits,
        "hit_rate": round(hit_rate, 4),
        "avg_confidence": round(avg_confidence, 4),
        "avg_coverage": round(avg_coverage, 4),
        "edge_vs_coverage": round(hit_rate - avg_coverage, 4),
        "calibration_gap": round(hit_rate - avg_confidence, 4),
        "abs_calibration_error": round(abs(hit_rate - avg_confidence), 4),
        "top_selected_count": top_selected_count,
        "top_hits": top_hits,
        "top_hit_rate": round(top_hit_rate, 4),
        "top_avg_confidence": round(top_avg_confidence, 4),
        "top_avg_coverage": round(top_avg_coverage, 4),
        "top_edge_vs_coverage": round(top_hit_rate - top_avg_coverage, 4),
        "weight_used": round(weight_used, 4),
    }


def _summarize_metrics_map(
    strategy_metrics: Mapping[str, Mapping[str, Any]],
    *,
    seed_size: int,
    evaluation_size: int,
    total_history_size: int,
    processing_times: Sequence[float],
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    strategies = [_summarize_metric(metric) for metric in strategy_metrics.values()]
    strategies.sort(key=lambda item: (item["edge_vs_coverage"], item["top_hit_rate"]), reverse=True)

    top_rounds = sum(int(metric["top_selected_count"]) for metric in strategy_metrics.values())
    top_hits = sum(int(metric["top_hits"]) for metric in strategy_metrics.values())
    top_confidence_sum = sum(float(metric["top_confidence_sum"]) for metric in strategy_metrics.values())
    top_coverage_sum = sum(float(metric["top_coverage_sum"]) for metric in strategy_metrics.values())
    top_hit_rate = _safe_divide(top_hits, top_rounds)
    top_avg_confidence = _safe_divide(top_confidence_sum, top_rounds)
    top_avg_coverage = _safe_divide(top_coverage_sum, top_rounds)

    summary = {
        "seed_size": seed_size,
        "rounds": evaluation_size,
        "history_size": total_history_size,
        "strategies": strategies,
        "processing": _summarize_processing(list(processing_times)),
        "top_recommendation": {
            "rounds": top_rounds,
            "hits": top_hits,
            "hit_rate": round(top_hit_rate, 4),
            "avg_confidence": round(top_avg_confidence, 4),
            "avg_coverage": round(top_avg_coverage, 4),
            "edge_vs_coverage": round(top_hit_rate - top_avg_coverage, 4),
            "calibration_gap": round(top_hit_rate - top_avg_confidence, 4),
            "abs_calibration_error": round(abs(top_hit_rate - top_avg_confidence), 4),
        },
    }
    if metadata:
        summary.update(metadata)
    return summary


def _merge_metric_maps(target: dict[str, dict[str, Any]], source: Mapping[str, Mapping[str, Any]]) -> None:
    for strategy_name, source_metric in source.items():
        target_metric = target.setdefault(
            strategy_name,
            _new_metric(source_metric["strategy"], source_metric["category"]),
        )
        for key in (
            "rounds",
            "hits",
            "confidence_sum",
            "coverage_sum",
            "top_selected_count",
            "top_hits",
            "top_confidence_sum",
            "top_coverage_sum",
            "weight_sum",
            "weight_observations",
        ):
            target_metric[key] += source_metric[key]


def _run_evaluation(
    seed_history: Sequence[int | str],
    evaluation_numbers: Sequence[int | str],
    *,
    minimum_confidence: float,
    initial_weights: Mapping[str, float] | None = None,
    variant: str = "european",
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], list[float]]:
    seed = validate_numbers(seed_history, variant=variant)
    evaluation = validate_numbers(evaluation_numbers, variant=variant)
    if not evaluation:
        raise ValueError("Evaluation requires at least one spin in the evaluation segment.")

    with TemporaryDirectory(prefix="push_ai_calibration_") as temp_dir:
        engine = RouletteEngine(
            auto_persist=False,
            table_id="calibration",
            variant=variant,
            store=JsonTableProfileStore(temp_dir),
        )
        if initial_weights:
            engine.set_strategy_weights(initial_weights, persist=False)
        if seed:
            engine.seed(seed, replace=True)

        strategy_metrics: dict[str, dict[str, Any]] = {}
        processing_times: list[float] = []

        for actual_number in evaluation:
            report = engine.analyze_current(minimum_confidence=minimum_confidence)
            processing_times.append(report.processing_ms)

            for rank, recommendation in enumerate(report.recommendations):
                metric = strategy_metrics.setdefault(
                    recommendation.strategy,
                    _new_metric(recommendation.strategy, recommendation.category),
                )
                hit = int(actual_number in recommendation.members)
                _update_metric(
                    metric,
                    hit=hit,
                    confidence=recommendation.weighted_score,
                    coverage=recommendation.coverage,
                    weight=recommendation.weight,
                    rank=rank,
                )

            engine.record_spin(actual_number)

        summary = _summarize_metrics_map(
            strategy_metrics,
            seed_size=len(seed),
            evaluation_size=len(evaluation),
            total_history_size=len(seed) + len(evaluation),
            processing_times=processing_times,
        )
        return summary, strategy_metrics, processing_times


def _train_weights(
    training_numbers: Sequence[int | str],
    *,
    burn_in: int,
    minimum_confidence: float,
    epochs: int,
    initial_weights: Mapping[str, float] | None = None,
    variant: str = "european",
) -> dict[str, Any]:
    validated = validate_numbers(training_numbers, variant=variant)
    if len(validated) <= burn_in:
        raise ValueError("Training segment must be larger than burn_in.")

    baseline_summary, _, _ = _run_evaluation(
        validated[:burn_in],
        validated[burn_in:],
        minimum_confidence=minimum_confidence,
        initial_weights=initial_weights,
        variant=variant,
    )

    passes = []
    current_weights = dict(initial_weights or {})
    latest_summary = baseline_summary

    for epoch in range(1, epochs + 1):
        current_weights = _suggest_weights(latest_summary["strategies"], current_weights or None)
        latest_summary, _, _ = _run_evaluation(
            validated[:burn_in],
            validated[burn_in:],
            minimum_confidence=minimum_confidence,
            initial_weights=current_weights,
            variant=variant,
        )
        passes.append(
            {
                "epoch": epoch,
                "weights_used": current_weights,
                "summary": latest_summary,
            }
        )

    return {
        "baseline": baseline_summary,
        "passes": passes,
        "suggested_weights": current_weights,
        "final_training_summary": latest_summary,
        "training_history_size": len(validated),
    }


def _suggest_weights(
    strategies: Sequence[dict[str, Any]],
    previous_weights: Mapping[str, float] | None = None,
) -> dict[str, float]:
    suggested: dict[str, float] = {}

    for item in strategies:
        previous_weight = float((previous_weights or {}).get(item["strategy"], item.get("weight_used", 1.0)))
        evidence = min(item["rounds"] / 240, 1.0)
        quality_signal = (
            (item["edge_vs_coverage"] * 1.9)
            + (item["top_edge_vs_coverage"] * 1.1)
            - (item["abs_calibration_error"] * 0.85)
        )
        moderated_delta = quality_signal * (0.55 + evidence * 0.45)
        suggested[item["strategy"]] = round(clamp(previous_weight + moderated_delta, 0.55, 1.65), 4)

    return suggested


def _build_validation_comparison(baseline: dict[str, Any], suggested: dict[str, Any]) -> dict[str, Any]:
    baseline_map = {item["strategy"]: item for item in baseline["strategies"]}
    suggested_map = {item["strategy"]: item for item in suggested["strategies"]}
    strategies = sorted(set(baseline_map) | set(suggested_map))

    rows = []
    for strategy_name in strategies:
        base = baseline_map.get(strategy_name)
        tuned = suggested_map.get(strategy_name)
        rows.append(
            {
                "strategy": strategy_name,
                "baseline_hit_rate": (base or {}).get("hit_rate", 0.0),
                "suggested_hit_rate": (tuned or {}).get("hit_rate", 0.0),
                "hit_rate_delta": round((tuned or {}).get("hit_rate", 0.0) - (base or {}).get("hit_rate", 0.0), 4),
                "baseline_edge": (base or {}).get("edge_vs_coverage", 0.0),
                "suggested_edge": (tuned or {}).get("edge_vs_coverage", 0.0),
                "edge_delta": round((tuned or {}).get("edge_vs_coverage", 0.0) - (base or {}).get("edge_vs_coverage", 0.0), 4),
                "baseline_calibration_error": (base or {}).get("abs_calibration_error", 0.0),
                "suggested_calibration_error": (tuned or {}).get("abs_calibration_error", 0.0),
                "calibration_error_delta": round(
                    (base or {}).get("abs_calibration_error", 0.0) - (tuned or {}).get("abs_calibration_error", 0.0),
                    4,
                ),
            }
        )

    return {
        "baseline_rounds": baseline["rounds"],
        "suggested_rounds": suggested["rounds"],
        "overall_top": {
            "baseline_hit_rate": baseline["top_recommendation"]["hit_rate"],
            "suggested_hit_rate": suggested["top_recommendation"]["hit_rate"],
            "hit_rate_delta": round(
                suggested["top_recommendation"]["hit_rate"] - baseline["top_recommendation"]["hit_rate"],
                4,
            ),
            "baseline_edge": baseline["top_recommendation"]["edge_vs_coverage"],
            "suggested_edge": suggested["top_recommendation"]["edge_vs_coverage"],
            "edge_delta": round(
                suggested["top_recommendation"]["edge_vs_coverage"] - baseline["top_recommendation"]["edge_vs_coverage"],
                4,
            ),
            "baseline_calibration_error": baseline["top_recommendation"]["abs_calibration_error"],
            "suggested_calibration_error": suggested["top_recommendation"]["abs_calibration_error"],
            "calibration_error_delta": round(
                baseline["top_recommendation"]["abs_calibration_error"]
                - suggested["top_recommendation"]["abs_calibration_error"],
                4,
            ),
        },
        "strategies": rows,
    }


def _compute_fold_stability(folds: Sequence[Mapping[str, Any]]) -> tuple[float, int]:
    if not folds:
        return 0.0, 0

    fold_scores: list[float] = []
    positive_folds = 0

    for fold in folds:
        overall = fold["validation"]["comparison"]["overall_top"]
        hit_strength = _scaled_delta(float(overall["hit_rate_delta"]), floor=-0.05, ceiling=0.05)
        edge_strength = _scaled_delta(float(overall["edge_delta"]), floor=-0.08, ceiling=0.08)
        calibration_strength = _scaled_delta(float(overall["calibration_error_delta"]), floor=-0.12, ceiling=0.12)
        fold_score = (hit_strength * 0.4) + (edge_strength * 0.25) + (calibration_strength * 0.35)
        fold_scores.append(fold_score)

        if (
            float(overall["hit_rate_delta"]) >= -0.01
            and float(overall["edge_delta"]) >= -0.03
            and float(overall["calibration_error_delta"]) >= 0.0
        ):
            positive_folds += 1

    return _safe_divide(sum(fold_scores), len(fold_scores)), positive_folds


def _build_production_promotion(
    *,
    validation_mode: str,
    requested_mode: str,
    history_size: int,
    final_summary: Mapping[str, Any],
    validation: Mapping[str, Any] | None = None,
    folds: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    mode_strength_map = {
        "replay": 0.25,
        "holdout": 0.72,
        "walk_forward": 0.95,
    }
    validation_strength_map = {
        "replay": "exploratory",
        "holdout": "moderate",
        "walk_forward": "strong",
    }

    validation_rounds = int(final_summary.get("rounds", 0))
    overall = (validation or {}).get("comparison", {}).get("overall_top")

    if overall:
        hit_rate_delta = float(overall["hit_rate_delta"])
        edge_delta = float(overall["edge_delta"])
        calibration_error_delta = float(overall["calibration_error_delta"])
    else:
        hit_rate_delta = 0.0
        edge_delta = 0.0
        calibration_error_delta = 0.0

    mode_strength = mode_strength_map[validation_mode]
    sample_strength = clamp(validation_rounds / 48, 0.0, 1.0)
    hit_strength = _scaled_delta(hit_rate_delta, floor=-0.08, ceiling=0.08)
    edge_strength = _scaled_delta(edge_delta, floor=-0.1, ceiling=0.1)
    calibration_strength = _scaled_delta(calibration_error_delta, floor=-0.12, ceiling=0.12)

    if validation_mode == "walk_forward":
        stability_strength, positive_folds = _compute_fold_stability(list(folds or ()))
        folds_analyzed = len(list(folds or ()))
    elif validation_mode == "holdout":
        checks = 0
        if hit_rate_delta >= -0.01:
            checks += 1
        if edge_delta >= -0.03:
            checks += 1
        if calibration_error_delta >= 0.0:
            checks += 1
        stability_strength = {
            0: 0.2,
            1: 0.45,
            2: 0.68,
            3: 0.88,
        }[checks]
        positive_folds = 1 if checks >= 2 else 0
        folds_analyzed = 1
    else:
        stability_strength = 0.2
        positive_folds = 0
        folds_analyzed = 0

    score = round(
        (mode_strength * 20)
        + (sample_strength * 20)
        + (hit_strength * 20)
        + (edge_strength * 15)
        + (calibration_strength * 15)
        + (stability_strength * 10),
        1,
    )

    if validation_mode == "replay":
        decision = "hold"
    elif score >= 74 and hit_rate_delta >= -0.01 and calibration_error_delta >= 0.0 and stability_strength >= 0.55:
        decision = "promote"
    elif score >= 60 and hit_rate_delta >= -0.03:
        decision = "review"
    else:
        decision = "hold"

    if decision == "promote":
        confidence = "high" if validation_mode == "walk_forward" else "medium"
    elif decision == "review":
        confidence = "medium"
    else:
        confidence = "low"

    reasons = [
        f"Validation strength is {validation_strength_map[validation_mode]} using {validation_mode}.",
        f"Top recommendation delta: hit_rate={round(hit_rate_delta, 4)}, edge={round(edge_delta, 4)}, calibration_error={round(calibration_error_delta, 4)}.",
    ]
    if validation_mode == "replay":
        reasons.append("Replay mode has no untouched validation window, so weights should not auto-promote to production.")
    elif validation_mode == "walk_forward":
        reasons.append(f"Walk-forward stability stayed positive in {positive_folds}/{folds_analyzed} folds.")
    else:
        reasons.append("Holdout mode checks one future segment, which is useful but less stable than multi-fold walk-forward.")

    if requested_mode == "auto":
        reasons.append("Validation mode was selected automatically from the available history size.")

    return {
        "decision": decision,
        "promote": decision == "promote",
        "score": score,
        "confidence": confidence,
        "validation_strength": validation_strength_map[validation_mode],
        "metrics": {
            "history_size": history_size,
            "validation_rounds": validation_rounds,
            "mode_strength": round(mode_strength, 4),
            "sample_strength": round(sample_strength, 4),
            "hit_strength": round(hit_strength, 4),
            "edge_strength": round(edge_strength, 4),
            "calibration_strength": round(calibration_strength, 4),
            "stability_strength": round(stability_strength, 4),
            "positive_folds": positive_folds,
            "folds_analyzed": folds_analyzed,
            "top_hit_rate_delta": round(hit_rate_delta, 4),
            "top_edge_delta": round(edge_delta, 4),
            "top_calibration_error_delta": round(calibration_error_delta, 4),
        },
        "thresholds": {
            "review_score": 60.0,
            "promote_score": 74.0,
            "minimum_hit_rate_delta_for_promote": -0.01,
            "minimum_calibration_error_delta_for_promote": 0.0,
        },
        "reasons": reasons,
    }


def _split_holdout(numbers: Sequence[int | str], *, burn_in: int, holdout_ratio: float, variant: str = "european") -> tuple[list[int], list[int]]:
    validated = validate_numbers(numbers, variant=variant)
    if not 0.1 <= holdout_ratio <= 0.5:
        raise ValueError("holdout_ratio must stay between 0.1 and 0.5.")

    min_train_size = burn_in + 1
    max_validation_size = len(validated) - min_train_size
    if max_validation_size < 1:
        raise ValueError("Not enough history for holdout validation with the selected burn_in.")

    validation_size = max(1, int(round(len(validated) * holdout_ratio)))
    validation_size = min(validation_size, max_validation_size)
    split_index = len(validated) - validation_size
    return validated[:split_index], validated[split_index:]


def _run_holdout_validation(
    numbers: Sequence[int | str],
    *,
    burn_in: int,
    minimum_confidence: float,
    epochs: int,
    holdout_ratio: float,
    initial_weights: Mapping[str, float] | None,
    variant: str = "european",
) -> dict[str, Any]:
    training_numbers, validation_numbers = _split_holdout(numbers, burn_in=burn_in, holdout_ratio=holdout_ratio, variant=variant)
    training = _train_weights(
        training_numbers,
        burn_in=burn_in,
        minimum_confidence=minimum_confidence,
        epochs=epochs,
        initial_weights=initial_weights,
        variant=variant,
    )
    baseline_validation, _, _ = _run_evaluation(
        training_numbers,
        validation_numbers,
        minimum_confidence=minimum_confidence,
        initial_weights=initial_weights,
        variant=variant,
    )
    suggested_validation, _, _ = _run_evaluation(
        training_numbers,
        validation_numbers,
        minimum_confidence=minimum_confidence,
        initial_weights=training["suggested_weights"],
        variant=variant,
    )
    return {
        "validation_mode": "holdout",
        "training": training,
        "validation": {
            "holdout_ratio": holdout_ratio,
            "training_history_size": len(training_numbers),
            "validation_history_size": len(validation_numbers),
            "baseline": baseline_validation,
            "suggested": suggested_validation,
            "comparison": _build_validation_comparison(baseline_validation, suggested_validation),
        },
        "suggested_weights": training["suggested_weights"],
        "final_summary": suggested_validation,
    }


def _run_walk_forward_validation(
    numbers: Sequence[int | str],
    *,
    burn_in: int,
    minimum_confidence: float,
    epochs: int,
    walk_forward_window: int,
    initial_weights: Mapping[str, float] | None,
    variant: str = "european",
) -> dict[str, Any]:
    validated = validate_numbers(numbers, variant=variant)
    if walk_forward_window < 2:
        raise ValueError("walk_forward_window must be at least 2.")

    min_train_size = max(burn_in + 1, walk_forward_window * 2)
    if len(validated) <= min_train_size:
        raise ValueError("Not enough history for walk-forward validation with the selected window.")

    aggregate_baseline_metrics: dict[str, dict[str, Any]] = {}
    aggregate_suggested_metrics: dict[str, dict[str, Any]] = {}
    aggregate_baseline_processing: list[float] = []
    aggregate_suggested_processing: list[float] = []
    folds: list[dict[str, Any]] = []
    latest_weights = dict(initial_weights or {})

    fold_index = 1
    for split_index in range(min_train_size, len(validated), walk_forward_window):
        validation_end = min(split_index + walk_forward_window, len(validated))
        training_numbers = validated[:split_index]
        validation_numbers = validated[split_index:validation_end]
        if not validation_numbers:
            break

        training = _train_weights(
            training_numbers,
            burn_in=burn_in,
            minimum_confidence=minimum_confidence,
            epochs=epochs,
            initial_weights=latest_weights or initial_weights,
            variant=variant,
        )
        latest_weights = training["suggested_weights"]

        baseline_validation, baseline_metrics, baseline_processing = _run_evaluation(
            training_numbers,
            validation_numbers,
            minimum_confidence=minimum_confidence,
            initial_weights=initial_weights,
            variant=variant,
        )
        suggested_validation, suggested_metrics, suggested_processing = _run_evaluation(
            training_numbers,
            validation_numbers,
            minimum_confidence=minimum_confidence,
            initial_weights=latest_weights,
            variant=variant,
        )

        _merge_metric_maps(aggregate_baseline_metrics, baseline_metrics)
        _merge_metric_maps(aggregate_suggested_metrics, suggested_metrics)
        aggregate_baseline_processing.extend(baseline_processing)
        aggregate_suggested_processing.extend(suggested_processing)

        folds.append(
            {
                "fold": fold_index,
                "train_history_size": len(training_numbers),
                "validation_history_size": len(validation_numbers),
                "suggested_weights": latest_weights,
                "training": training["final_training_summary"],
                "validation": {
                    "baseline": baseline_validation,
                    "suggested": suggested_validation,
                    "comparison": _build_validation_comparison(baseline_validation, suggested_validation),
                },
            }
        )
        fold_index += 1

    if not folds:
        raise ValueError("Walk-forward validation could not create any folds.")

    total_validation_rounds = sum(fold["validation_history_size"] for fold in folds)
    baseline_aggregate = _summarize_metrics_map(
        aggregate_baseline_metrics,
        seed_size=0,
        evaluation_size=total_validation_rounds,
        total_history_size=total_validation_rounds,
        processing_times=aggregate_baseline_processing,
        metadata={"folds": len(folds)},
    )
    suggested_aggregate = _summarize_metrics_map(
        aggregate_suggested_metrics,
        seed_size=0,
        evaluation_size=total_validation_rounds,
        total_history_size=total_validation_rounds,
        processing_times=aggregate_suggested_processing,
        metadata={"folds": len(folds)},
    )

    return {
        "validation_mode": "walk_forward",
        "walk_forward_window": walk_forward_window,
        "folds": folds,
        "validation": {
            "baseline": baseline_aggregate,
            "suggested": suggested_aggregate,
            "comparison": _build_validation_comparison(baseline_aggregate, suggested_aggregate),
        },
        "suggested_weights": latest_weights,
        "final_summary": suggested_aggregate,
    }


def calibrate_strategy_weights(
    numbers: Sequence[int | str],
    *,
    burn_in: int = 24,
    minimum_confidence: float = 0.0,
    epochs: int = 2,
    initial_weights: Mapping[str, float] | None = None,
    validation_mode: str = "auto",
    holdout_ratio: float = 0.3,
    walk_forward_window: int = 12,
    variant: str = "european",
) -> dict[str, Any]:
    validated = validate_numbers(numbers, variant=variant)
    if epochs < 1:
        raise ValueError("epochs must be at least 1.")

    requested_mode = validation_mode.strip().lower()
    if requested_mode not in {"auto", "replay", "holdout", "walk_forward"}:
        raise ValueError("validation_mode must be one of: auto, replay, holdout, walk_forward.")

    normalized_mode = requested_mode
    if requested_mode == "auto":
        normalized_mode = _recommend_validation_mode(
            len(validated),
            burn_in=burn_in,
            holdout_ratio=holdout_ratio,
            walk_forward_window=walk_forward_window,
        )["selected_mode"]

    mode_selection = _build_mode_selection(
        requested_mode,
        normalized_mode,
        history_size=len(validated),
        burn_in=burn_in,
        holdout_ratio=holdout_ratio,
        walk_forward_window=walk_forward_window,
    )

    if normalized_mode == "replay":
        training = _train_weights(
            validated,
            burn_in=burn_in,
            minimum_confidence=minimum_confidence,
            epochs=epochs,
            initial_weights=initial_weights,
            variant=variant,
        )
        return {
            "engine": "PUSH AI",
            "variant": variant,
            "history_size": len(validated),
            "burn_in": burn_in,
            "minimum_confidence": minimum_confidence,
            "epochs": epochs,
            "requested_validation_mode": requested_mode,
            "validation_mode": "replay",
            "mode_selection": mode_selection,
            "baseline": training["baseline"],
            "passes": training["passes"],
            "suggested_weights": training["suggested_weights"],
            "final_summary": training["final_training_summary"],
            "promotion": _build_production_promotion(
                validation_mode="replay",
                requested_mode=requested_mode,
                history_size=len(validated),
                final_summary=training["final_training_summary"],
            ),
            "notes": [
                "Replay mode calibrates on the full dataset and is best for quick exploration, not trust estimation.",
                "Use holdout or walk_forward when you want stronger out-of-sample validation.",
            ],
        }

    if normalized_mode == "holdout":
        result = _run_holdout_validation(
            validated,
            burn_in=burn_in,
            minimum_confidence=minimum_confidence,
            epochs=epochs,
            holdout_ratio=holdout_ratio,
            initial_weights=initial_weights,
            variant=variant,
        )
        return {
            "engine": "PUSH AI",
            "variant": variant,
            "history_size": len(validated),
            "burn_in": burn_in,
            "minimum_confidence": minimum_confidence,
            "epochs": epochs,
            "requested_validation_mode": requested_mode,
            **result,
            "mode_selection": mode_selection,
            "promotion": _build_production_promotion(
                validation_mode="holdout",
                requested_mode=requested_mode,
                history_size=len(validated),
                final_summary=result["final_summary"],
                validation=result["validation"],
            ),
            "notes": [
                "Holdout mode tunes weights on the training split and validates them on a later untouched segment.",
                "Suggested weights should be preferred only when the validation summary stays competitive or improves.",
            ],
        }

    result = _run_walk_forward_validation(
        validated,
        burn_in=burn_in,
        minimum_confidence=minimum_confidence,
        epochs=epochs,
        walk_forward_window=walk_forward_window,
        initial_weights=initial_weights,
        variant=variant,
    )
    return {
        "engine": "PUSH AI",
        "variant": variant,
        "history_size": len(validated),
        "burn_in": burn_in,
        "minimum_confidence": minimum_confidence,
        "epochs": epochs,
        "requested_validation_mode": requested_mode,
        **result,
        "mode_selection": mode_selection,
        "promotion": _build_production_promotion(
            validation_mode="walk_forward",
            requested_mode=requested_mode,
            history_size=len(validated),
            final_summary=result["final_summary"],
            validation=result["validation"],
            folds=result["folds"],
        ),
        "notes": [
            "Walk-forward mode repeatedly tunes on the past and validates on the next window, which is the strongest robustness check in this calibrator.",
            "Look at fold-to-fold stability before promoting weights to default production values.",
        ],
    }
