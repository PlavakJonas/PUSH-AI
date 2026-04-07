from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from statistics import quantiles
from time import perf_counter
from typing import Any, Mapping, Sequence

from ._version import __version__
from .analytics import build_statistics, clamp, validate_numbers
from .constants import display_number, get_layout, normalize_variant
from .dataset import JsonlDatasetRecorder, build_dataset_entry
from .models import AnalysisReport, Recommendation, StrategyResult
from .neural import TinyStrategyNetwork
from .persistence import BaseTableProfileStore, TableProfileStore
from .plugins import load_plugin_strategies
from .risk import build_risk_advice, normalize_risk_policy
from .strategies import BaseStrategy, default_strategies


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bucket_label(score: float) -> str:
    percentage = int(clamp(score, 0.0, 0.99) * 100)
    floor = (percentage // 10) * 10
    floor = min(max(floor, 0), 90)
    ceiling = 99 if floor == 90 else floor + 9
    return f"{floor:02d}-{ceiling:02d}"


def _bucket_midpoint(label: str) -> float:
    lower, upper = label.split("-")
    return (int(lower) + int(upper)) / 200


def _promotion_semaphore(decision: str) -> str:
    normalized = str(decision or "").strip().lower()
    if normalized == "promote":
        return "green"
    if normalized == "review":
        return "yellow"
    return "red"


class RouletteEngine:
    """Fast local roulette analysis engine built for short betting windows."""

    def __init__(
        self,
        *,
        name: str = "PUSH AI",
        variant: str = "european",
        max_history: int = 512,
        learning_rate: float = 0.05,
        strategies: Sequence[BaseStrategy] | None = None,
        table_id: str = "default",
        store: BaseTableProfileStore | None = None,
        auto_persist: bool = True,
        plugin_directories: Sequence[str] | None = None,
        strategy_selection_mode: str = "all",
        max_active_strategies: int = 4,
        hybrid_model_enabled: bool = False,
        neural_network_enabled: bool = True,
        max_confidence_cap: float = 0.92,
        risk_policy: Mapping[str, Any] | None = None,
        dataset_path: str | None = None,
        dataset_recording: bool = False,
    ) -> None:
        self.name = name
        self.variant = normalize_variant(variant)
        self.max_history = max_history
        self.learning_rate = learning_rate
        self.auto_persist = auto_persist
        self.store = store or TableProfileStore()
        self.table_id = self.store.normalize_table_id(table_id)
        self.plugin_directories = [str(path) for path in (plugin_directories or ())]
        self.strategy_selection_mode = strategy_selection_mode
        self.max_active_strategies = max(int(max_active_strategies), 1)
        self.hybrid_model_enabled = bool(hybrid_model_enabled)
        self.neural_network_enabled = bool(neural_network_enabled)
        self.neural_hidden_size = 8
        self.neural_blend_ratio = 0.18
        self.max_confidence_cap = clamp(float(max_confidence_cap), 0.5, 0.99)
        self.risk_policy = normalize_risk_policy(risk_policy)
        self.dataset_path = dataset_path
        self.dataset_recording = bool(dataset_recording and dataset_path)
        self.dataset_recorder = JsonlDatasetRecorder(dataset_path) if self.dataset_recording and dataset_path else None
        self.history: deque[int] = deque(maxlen=max_history)
        self.strategies: list[BaseStrategy] = []
        self.weights: dict[str, float] = {}
        self.metrics: dict[str, dict[str, float | int]] = {}
        self.strategy_networks: dict[str, TinyStrategyNetwork] = {}
        self._pending_feedback: list[dict[str, Any]] = []
        self.created_at = _utcnow()
        self.updated_at = self.created_at
        self.runtime_metrics = self._empty_runtime_metrics()
        self.calibration = self._empty_calibration()
        self.promotion_history: list[dict[str, Any]] = []
        self.decision_log: list[dict[str, Any]] = []

        initial_strategies = default_strategies() if strategies is None else list(strategies)
        initial_strategies.extend(load_plugin_strategies(self.plugin_directories))
        for strategy in initial_strategies:
            self.register_strategy(strategy)

        loaded = self.store.load(self.table_id)
        if loaded is not None:
            self._restore_from_payload(loaded)
        elif self.auto_persist:
            self.save_table()

    def register_strategy(self, strategy: BaseStrategy) -> None:
        if any(existing.name == strategy.name for existing in self.strategies):
            raise ValueError(f"Strategy {strategy.name!r} is already registered.")

        self.strategies.append(strategy)
        self.weights[strategy.name] = 1.0
        self.metrics[strategy.name] = {"evaluations": 0, "hits": 0, "last_delta": 0.0, "coverage_sum": 0.0}
        self.calibration["strategies"][strategy.name] = self._empty_bucket_map()
        self.strategy_networks[strategy.name] = self._fresh_strategy_network(strategy.name)

    def reset(self, *, keep_learning_state: bool = False) -> None:
        self.history = deque(maxlen=self.max_history)
        self._pending_feedback.clear()
        self.runtime_metrics = self._empty_runtime_metrics()
        self.calibration = self._empty_calibration()
        self.promotion_history = []
        self.decision_log = []
        self.created_at = _utcnow()
        self.updated_at = self.created_at

        if not keep_learning_state:
            for strategy in self.strategies:
                self.weights[strategy.name] = 1.0
                self.metrics[strategy.name] = {"evaluations": 0, "hits": 0, "last_delta": 0.0, "coverage_sum": 0.0}
                self.calibration["strategies"][strategy.name] = self._empty_bucket_map()
                self.strategy_networks[strategy.name] = self._fresh_strategy_network(strategy.name)
        else:
            for strategy in self.strategies:
                self.calibration["strategies"][strategy.name] = self._empty_bucket_map()

        self._touch()
        self._auto_save()

    def seed(self, numbers: Sequence[int | str], *, replace: bool = True, reset_learning: bool = False) -> dict[str, int]:
        validated = validate_numbers(numbers, variant=self.variant)
        if replace:
            self.reset(keep_learning_state=not reset_learning)

        for number in validated:
            self.history.append(number)

        self.runtime_metrics["spins_recorded"] = len(self.history)
        self._pending_feedback.clear()
        self._touch()
        self._auto_save()
        return {"history_size": len(self.history), "loaded": len(validated)}

    def analyze(self, numbers: Sequence[int | str], *, minimum_confidence: float = 0.55) -> AnalysisReport:
        validated = tuple(validate_numbers(numbers, variant=self.variant))
        return self._build_report(validated, minimum_confidence=minimum_confidence, track_feedback=False)

    def analyze_current(self, *, minimum_confidence: float = 0.55) -> AnalysisReport:
        return self._build_report(tuple(self.history), minimum_confidence=minimum_confidence, track_feedback=True)

    def record_spin(self, number: int | str) -> dict[str, int]:
        validated_number = validate_numbers([number], variant=self.variant)[0]
        feedback_snapshot = list(self._pending_feedback)
        if self._pending_feedback:
            self._apply_feedback(validated_number)

        if feedback_snapshot and self.dataset_recorder is not None:
            self.dataset_recorder.record(
                build_dataset_entry(
                    table_id=self.table_id,
                    variant=self.variant,
                    history=feedback_snapshot[0].get("history_snapshot", []),
                    recommendations=[
                        {
                            "strategy": item["strategy"],
                            "label": item["label"],
                            "category": item["category"],
                            "members": list(item["members"]),
                            "members_display": item.get("members_display", []),
                            "coverage": round(float(item["coverage"]), 4),
                            "weighted_score": round(float(item["weighted_score"]), 4),
                            "rank": int(item["rank"]),
                        }
                        for item in feedback_snapshot
                    ],
                    actual_number=validated_number,
                    recorded_at=_utcnow(),
                    risk_advice=feedback_snapshot[0].get("risk_advice"),
                )
            )

        self.history.append(validated_number)
        self.runtime_metrics["spins_recorded"] = len(self.history)
        self._touch()
        self._auto_save()
        return {"accepted_number": validated_number, "history_size": len(self.history)}

    def update_config(
        self,
        *,
        variant: str | None = None,
        learning_rate: float | None = None,
        max_history: int | None = None,
        auto_persist: bool | None = None,
        strategy_selection_mode: str | None = None,
        max_active_strategies: int | None = None,
        hybrid_model_enabled: bool | None = None,
        neural_network_enabled: bool | None = None,
        max_confidence_cap: float | None = None,
        risk_policy: Mapping[str, Any] | None = None,
        dataset_path: str | None = None,
        dataset_recording: bool | None = None,
    ) -> dict[str, Any]:
        if variant is not None:
            normalized_variant = normalize_variant(variant)
            validate_numbers(list(self.history), variant=normalized_variant)
            self.variant = normalized_variant

        if learning_rate is not None:
            if learning_rate <= 0:
                raise ValueError("learning_rate must be greater than zero.")
            self.learning_rate = learning_rate

        if max_history is not None:
            if max_history < 16:
                raise ValueError("max_history must be at least 16.")
            if max_history != self.max_history:
                self.max_history = max_history
                self.history = deque(list(self.history)[-max_history:], maxlen=max_history)
                self.runtime_metrics["spins_recorded"] = len(self.history)

        if auto_persist is not None:
            self.auto_persist = auto_persist

        if strategy_selection_mode is not None:
            normalized_mode = strategy_selection_mode.strip().lower()
            if normalized_mode not in {"all", "adaptive"}:
                raise ValueError("strategy_selection_mode must be 'all' or 'adaptive'.")
            self.strategy_selection_mode = normalized_mode

        if max_active_strategies is not None:
            if max_active_strategies < 1:
                raise ValueError("max_active_strategies must be at least 1.")
            self.max_active_strategies = max_active_strategies

        if hybrid_model_enabled is not None:
            self.hybrid_model_enabled = hybrid_model_enabled

        if neural_network_enabled is not None:
            self.neural_network_enabled = neural_network_enabled

        if max_confidence_cap is not None:
            self.max_confidence_cap = clamp(float(max_confidence_cap), 0.5, 0.99)

        if risk_policy is not None:
            self.risk_policy = normalize_risk_policy(risk_policy)

        if dataset_path is not None:
            self.dataset_path = dataset_path or None

        if dataset_recording is not None:
            self.dataset_recording = bool(dataset_recording and self.dataset_path)
        elif self.dataset_recording and self.dataset_path:
            self.dataset_recording = True

        self.dataset_recorder = JsonlDatasetRecorder(self.dataset_path) if self.dataset_recording and self.dataset_path else None
        for network in self.strategy_networks.values():
            network.set_learning_rate(self._network_learning_rate())

        self._touch()
        self._auto_save()
        return self.snapshot_state()

    def set_strategy_weights(
        self,
        weights: Mapping[str, float],
        *,
        persist: bool = True,
    ) -> dict[str, float]:
        applied: dict[str, float] = {}
        for strategy_name, raw_value in weights.items():
            if strategy_name not in self.weights:
                raise ValueError(f"Unknown strategy: {strategy_name}")
            applied_value = round(clamp(float(raw_value), 0.55, 1.65), 4)
            self.weights[strategy_name] = applied_value
            applied[strategy_name] = applied_value

        self._touch()
        if persist:
            self.save_table()
        return applied

    def record_promotion_result(
        self,
        result: Mapping[str, Any],
        *,
        applied: bool = False,
        persist: bool = True,
    ) -> dict[str, Any]:
        promotion = result.get("promotion")
        if not isinstance(promotion, Mapping):
            raise ValueError("Calibration result does not include promotion data.")

        metrics = promotion.get("metrics", {})
        if not isinstance(metrics, Mapping):
            metrics = {}

        mode_selection = result.get("mode_selection", {})
        if not isinstance(mode_selection, Mapping):
            mode_selection = {}

        decision = str(promotion.get("decision", "hold"))
        entry = {
            "recorded_at": _utcnow(),
            "table_id": self.table_id,
            "requested_mode": str(result.get("requested_validation_mode", result.get("validation_mode", "auto"))),
            "selected_mode": str(result.get("validation_mode", "replay")),
            "decision": decision,
            "promote": bool(promotion.get("promote", False)),
            "score": round(float(promotion.get("score", 0.0)), 1),
            "confidence": str(promotion.get("confidence", "low")),
            "validation_strength": str(promotion.get("validation_strength", "exploratory")),
            "semaphore": _promotion_semaphore(decision),
            "history_size": int(result.get("history_size", len(self.history))),
            "validation_rounds": int(metrics.get("validation_rounds", result.get("final_summary", {}).get("rounds", 0))),
            "top_hit_rate_delta": round(float(metrics.get("top_hit_rate_delta", 0.0)), 4),
            "top_edge_delta": round(float(metrics.get("top_edge_delta", 0.0)), 4),
            "top_calibration_error_delta": round(float(metrics.get("top_calibration_error_delta", 0.0)), 4),
            "applied": applied,
            "reason": str(mode_selection.get("reason", "")),
            "reasons": [str(item) for item in promotion.get("reasons", [])[:4]],
        }

        self.promotion_history.append(entry)
        self.promotion_history = self.promotion_history[-24:]
        self._touch()
        if persist:
            self.save_table()
        return entry

    def save_table(self, table_id: str | None = None) -> dict[str, Any]:
        if table_id is not None:
            self.table_id = self.store.normalize_table_id(table_id)

        payload = self._serialize_state()
        location = self.store.save(self.table_id, payload)
        return {
            "table_id": self.table_id,
            "storage_backend": self.store.backend_name,
            "location": str(location),
            "path": str(location),
            "history_size": len(self.history),
            "updated_at": self.updated_at,
        }

    def load_table(self, table_id: str, *, create: bool = True) -> dict[str, Any]:
        normalized = self.store.normalize_table_id(table_id)
        payload = self.store.load(normalized)
        self.table_id = normalized

        if payload is None:
            self.reset(keep_learning_state=False)
            if create:
                self.save_table()
            return {
                "table_id": self.table_id,
                "loaded": False,
                "storage_backend": self.store.backend_name,
                "history_size": 0,
                "location": self.store.location_for(self.table_id),
                "path": self.store.location_for(self.table_id),
            }

        self._restore_from_payload(payload)
        if self.auto_persist:
            self.save_table()
        return {
            "table_id": self.table_id,
            "loaded": True,
            "storage_backend": self.store.backend_name,
            "history_size": len(self.history),
            "location": self.store.location_for(self.table_id),
            "path": self.store.location_for(self.table_id),
        }

    def list_tables(self) -> list[dict[str, Any]]:
        return self.store.list_profiles()

    def snapshot_state(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "variant": self.variant,
            "table_id": self.table_id,
            "history_size": len(self.history),
            "history": list(self.history),
            "learning_rate": self.learning_rate,
            "max_history": self.max_history,
            "auto_persist": self.auto_persist,
            "strategy_selection_mode": self.strategy_selection_mode,
            "max_active_strategies": self.max_active_strategies,
            "hybrid_model_enabled": self.hybrid_model_enabled,
            "neural_network_enabled": self.neural_network_enabled,
            "max_confidence_cap": round(self.max_confidence_cap, 4),
            "profile": {
                "created_at": self.created_at,
                "updated_at": self.updated_at,
                "storage_backend": self.store.backend_name,
                "storage_path": self.store.location_for(self.table_id),
            },
            "learning": self._learning_state(),
            "runtime": self._runtime_summary(),
            "promotion": self._promotion_summary(),
            "neural_network": self._neural_summary(),
            "risk_policy": self.risk_policy,
            "dataset": {
                "enabled": self.dataset_recording,
                "path": self.dataset_path,
            },
            "audit": {
                "decision_log_size": len(self.decision_log),
                "recent_decisions": list(reversed(self.decision_log[-10:])),
            },
        }

    def dashboard_metrics(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": __version__,
            "table_id": self.table_id,
            "config": {
                "variant": self.variant,
                "learning_rate": round(self.learning_rate, 4),
                "max_history": self.max_history,
                "auto_persist": self.auto_persist,
                "strategy_selection_mode": self.strategy_selection_mode,
                "max_active_strategies": self.max_active_strategies,
                "hybrid_model_enabled": self.hybrid_model_enabled,
                "neural_network_enabled": self.neural_network_enabled,
                "max_confidence_cap": round(self.max_confidence_cap, 4),
            },
            "profile": {
                "created_at": self.created_at,
                "updated_at": self.updated_at,
                "storage_backend": self.store.backend_name,
                "storage_path": self.store.location_for(self.table_id),
                "available_profiles": self.list_tables(),
            },
            "session": {
                "history_size": len(self.history),
                "last_numbers": list(self.history)[-12:],
                "pending_feedback": len(self._pending_feedback),
            },
            "performance": self._runtime_summary(),
            "quality": {
                "top_prediction_hit_rate": self._safe_divide(
                    self.runtime_metrics["top_prediction_hits"],
                    self.runtime_metrics["top_prediction_evaluations"],
                ),
                "top_prediction_evaluations": int(self.runtime_metrics["top_prediction_evaluations"]),
                "top_prediction_hits": int(self.runtime_metrics["top_prediction_hits"]),
            },
            "strategies": self._strategy_dashboard_rows(),
            "calibration": self._calibration_summary(),
            "promotion": self._promotion_summary(),
            "distribution": self._distribution_summary(),
            "streaks": self._streak_summary(),
            "benchmark": self._strategy_benchmark_rows(),
            "neural": self._neural_summary(),
            "guardrails": {
                "max_confidence_cap": round(self.max_confidence_cap, 4),
                "risk_policy_enabled": self.risk_policy["enabled"],
                "decision_log_size": len(self.decision_log),
            },
            "audit": {
                "recent_decisions": list(reversed(self.decision_log[-20:])),
            },
            "dataset": {
                "enabled": self.dataset_recording,
                "path": self.dataset_path,
            },
        }

    def _estimated_strategy_calibration_error(self, strategy_name: str) -> float:
        buckets = self.calibration["strategies"].get(strategy_name, {})
        total = 0
        weighted_error = 0.0
        for label, bucket in buckets.items():
            count = int(bucket["count"])
            hits = int(bucket["hits"])
            if count == 0:
                continue
            expected = _bucket_midpoint(label)
            hit_rate = hits / count
            weighted_error += abs(hit_rate - expected) * count
            total += count
        return round((weighted_error / total) if total else 0.0, 4)

    def _active_strategies(self) -> list[BaseStrategy]:
        if self.strategy_selection_mode == "all" or len(self.strategies) <= self.max_active_strategies:
            return list(self.strategies)

        scored = []
        for strategy in self.strategies:
            metrics = self.metrics[strategy.name]
            evaluations = int(metrics["evaluations"])
            hit_rate = (int(metrics["hits"]) / evaluations) if evaluations else 0.5
            calibration_error = self._estimated_strategy_calibration_error(strategy.name)
            score = (
                self.weights[strategy.name] * 0.45
                + hit_rate * 0.4
                + (1.0 - calibration_error) * 0.15
            )
            scored.append((score, strategy))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [strategy for _, strategy in scored[: self.max_active_strategies]]

    def _hybrid_multiplier(self, strategy_name: str) -> float:
        if not self.hybrid_model_enabled:
            return 1.0
        metrics = self.metrics[strategy_name]
        evaluations = int(metrics["evaluations"])
        hit_rate = (int(metrics["hits"]) / evaluations) if evaluations else 0.5
        calibration_error = self._estimated_strategy_calibration_error(strategy_name)
        confidence_boost = 0.92 + (hit_rate * 0.25) - (calibration_error * 0.2)
        return clamp(confidence_boost, 0.82, 1.18)

    def _register_strategy_processing(self, strategy_name: str, elapsed_ms: float) -> None:
        strategy_processing = self.runtime_metrics["strategy_processing"].setdefault(
            strategy_name,
            {
                "count": 0,
                "average_ms": 0.0,
                "max_ms": 0.0,
                "recent_ms": [],
            },
        )
        strategy_processing["count"] += 1
        previous_total = strategy_processing["average_ms"] * (strategy_processing["count"] - 1)
        strategy_processing["average_ms"] = round((previous_total + elapsed_ms) / strategy_processing["count"], 4)
        strategy_processing["max_ms"] = round(max(float(strategy_processing["max_ms"]), elapsed_ms), 4)
        strategy_processing["recent_ms"].append(round(elapsed_ms, 4))
        if len(strategy_processing["recent_ms"]) > 80:
            del strategy_processing["recent_ms"][:-80]

    def _strategy_benchmark_rows(self) -> list[dict[str, Any]]:
        rows = []
        for strategy in self.strategies:
            stats = self.runtime_metrics["strategy_processing"].get(strategy.name, {})
            recent = list(stats.get("recent_ms", []))
            if len(recent) >= 2:
                p95 = round(quantiles(recent, n=20, method="inclusive")[-1], 4)
            elif recent:
                p95 = round(recent[0], 4)
            else:
                p95 = 0.0
            rows.append(
                {
                    "strategy": strategy.name,
                    "count": int(stats.get("count", 0)),
                    "average_ms": round(float(stats.get("average_ms", 0.0)), 4),
                    "max_ms": round(float(stats.get("max_ms", 0.0)), 4),
                    "p95_ms": p95,
                }
            )
        rows.sort(key=lambda item: item["average_ms"])
        return rows

    def _distribution_summary(self) -> dict[str, Any]:
        statistics = build_statistics(list(self.history), variant=self.variant)
        distribution = statistics["distribution"]
        top = sorted(distribution, key=lambda item: (-item["hits"], item["number"]))[:12]
        return {
            "distribution": distribution,
            "top_numbers": top,
            "hot_numbers": statistics["hot_numbers"],
            "cold_numbers": statistics["cold_numbers"],
        }

    def _streak_summary(self) -> dict[str, Any]:
        statistics = build_statistics(list(self.history), variant=self.variant)
        return {
            "current_streaks": statistics["current_streaks"],
            "dominant_streak": statistics["dominant_streak"],
            "last_numbers_display": statistics["last_numbers_display"],
        }

    def _network_learning_rate(self) -> float:
        return clamp(self.learning_rate * 0.35, 0.003, 0.04)

    def _fresh_strategy_network(self, strategy_name: str) -> TinyStrategyNetwork:
        return TinyStrategyNetwork.seeded(
            input_size=13,
            hidden_size=self.neural_hidden_size,
            learning_rate=self._network_learning_rate(),
            seed_source=f"{self.table_id}:{strategy_name}:{self.variant}",
        )

    def _neural_features(
        self,
        strategy_name: str,
        *,
        numbers: Sequence[int],
        statistics: Mapping[str, Any],
        raw_score: float,
        coverage: float,
    ) -> list[float]:
        history_size = len(numbers)
        metrics = self.metrics[strategy_name]
        evaluations = int(metrics["evaluations"])
        hit_rate = (int(metrics["hits"]) / evaluations) if evaluations else 0.5
        avg_coverage = (float(metrics["coverage_sum"]) / evaluations) if evaluations else coverage
        dominant_length = int(statistics["dominant_streak"]["length"]) if statistics.get("dominant_streak") else 0
        zero_gap = statistics.get("zero_gap")
        zero_gap_feature = 0.0 if zero_gap is None else 1.0 / (1.0 + float(zero_gap))
        sector_balance = statistics.get("sector_balance", {})
        sector_pressure = max((abs(float(item["pressure"])) for item in sector_balance.values()), default=0.0)
        history_fill = history_size / max(self.max_history, 1)
        return [
            clamp(float(raw_score), 0.0, 1.0),
            clamp(float(coverage), 0.0, 1.0),
            clamp(self.weights[strategy_name] / 1.65, 0.0, 1.0),
            clamp(hit_rate, 0.0, 1.0),
            clamp(avg_coverage, 0.0, 1.0),
            clamp(1.0 - self._estimated_strategy_calibration_error(strategy_name), 0.0, 1.0),
            clamp(float(statistics.get("entropy", 0.0)), 0.0, 1.0),
            clamp(float(statistics.get("zero_count", 0)) / max(history_size, 1), 0.0, 1.0),
            clamp(zero_gap_feature, 0.0, 1.0),
            clamp(dominant_length / 12, 0.0, 1.0),
            clamp(float(statistics.get("neighbor_band", {}).get("recent_density", 0.0)), 0.0, 1.0),
            clamp(sector_pressure, 0.0, 1.0),
            clamp(history_fill, 0.0, 1.0),
        ]

    def _predict_neural_score(self, strategy_name: str, features: Sequence[float]) -> float:
        network = self.strategy_networks[strategy_name]
        return clamp(network.predict(features), 0.02, 0.98)

    def _neural_summary(self) -> dict[str, Any]:
        rows = []
        for strategy in self.strategies:
            summary = self.strategy_networks[strategy.name].summary()
            rows.append({"strategy": strategy.name, **summary})
        average_prediction = (
            sum(float(row["last_prediction"]) for row in rows) / len(rows)
            if rows
            else 0.0
        )
        total_training_steps = sum(int(row["training_steps"]) for row in rows)
        trained_strategies = sum(1 for row in rows if int(row["training_steps"]) > 0)
        return {
            "enabled": self.neural_network_enabled,
            "blend_ratio": round(self.neural_blend_ratio, 4),
            "hidden_size": self.neural_hidden_size,
            "total_training_steps": total_training_steps,
            "trained_strategies": trained_strategies,
            "average_prediction": round(average_prediction, 4),
            "strategies": rows,
        }

    def _append_decision_log(
        self,
        recommendations: Sequence[Recommendation],
        *,
        history_snapshot: Sequence[int],
        minimum_confidence: float,
        risk_advice: Mapping[str, Any],
    ) -> None:
        top = recommendations[0] if recommendations else None
        self.decision_log.append(
            {
                "recorded_at": _utcnow(),
                "table_id": self.table_id,
                "variant": self.variant,
                "history_size": len(history_snapshot),
                "minimum_confidence": round(minimum_confidence, 4),
                "top_strategy": top.strategy if top else None,
                "top_label": top.label if top else None,
                "top_confidence": round(top.weighted_score, 4) if top else 0.0,
                "top_coverage": round(top.coverage, 4) if top else 0.0,
                "recommendations": [item.to_dict() for item in recommendations[:5]],
                "risk_advice": dict(risk_advice),
            }
        )
        self.decision_log = self.decision_log[-200:]

    def _apply_feedback(self, actual_number: int) -> None:
        top_strategy: str | None = None
        for item in self._pending_feedback:
            strategy_name = item["strategy"]
            members = item["members"]
            coverage = item["coverage"]
            confidence = item["weighted_score"]
            hit = 1.0 if actual_number in members else 0.0
            delta = self.learning_rate * (hit - coverage)

            self.weights[strategy_name] = clamp(self.weights[strategy_name] + delta, 0.55, 1.65)
            self.metrics[strategy_name]["evaluations"] += 1
            self.metrics[strategy_name]["hits"] += int(hit)
            self.metrics[strategy_name]["last_delta"] = round(delta, 4)
            self.metrics[strategy_name]["coverage_sum"] += coverage

            self._update_calibration(strategy_name=strategy_name, confidence=confidence, hit=bool(hit))
            neural_features = item.get("neural_features", [])
            if neural_features:
                self.strategy_networks[strategy_name].train(neural_features, hit)

            if item["rank"] == 0:
                top_strategy = strategy_name
                self.runtime_metrics["top_prediction_evaluations"] += 1
                self.runtime_metrics["top_prediction_hits"] += int(hit)
                self.runtime_metrics["cumulative_top_result_units"] += 1 if hit else -1

        if top_strategy is not None:
            self.runtime_metrics["last_top_strategy"] = top_strategy

        self._pending_feedback.clear()

    def _build_report(
        self,
        numbers: Sequence[int],
        *,
        minimum_confidence: float,
        track_feedback: bool,
    ) -> AnalysisReport:
        started = perf_counter()
        history_snapshot = tuple(numbers)
        statistics = build_statistics(numbers, variant=self.variant)
        strategy_results: list[StrategyResult] = []
        all_recommendations: list[Recommendation] = []
        recommendation_features: list[list[float]] = []
        active_strategies = self._active_strategies()

        for strategy in active_strategies:
            strategy_started = perf_counter()
            result = strategy.analyze(numbers, statistics, self.weights[strategy.name])
            strategy_elapsed_ms = (perf_counter() - strategy_started) * 1000
            self._register_strategy_processing(strategy.name, strategy_elapsed_ms)
            strategy_results.append(result)
            best = result.best()
            base_weighted_score = clamp(
                best.score
                * clamp(self.weights[strategy.name], 0.7, 1.3)
                * self._hybrid_multiplier(strategy.name),
                0.0,
                self.max_confidence_cap,
            )
            neural_features = self._neural_features(
                strategy.name,
                numbers=numbers,
                statistics=statistics,
                raw_score=best.score,
                coverage=best.coverage,
            )
            neural_score = self._predict_neural_score(strategy.name, neural_features)
            weighted_score = (
                clamp(
                    (base_weighted_score * (1.0 - self.neural_blend_ratio))
                    + (neural_score * self.neural_blend_ratio),
                    0.0,
                    self.max_confidence_cap,
                )
                if self.neural_network_enabled
                else base_weighted_score
            )
            all_recommendations.append(
                Recommendation(
                    strategy=result.strategy,
                    category=result.category,
                    key=best.key,
                    label=best.label,
                    confidence=round(weighted_score * 100),
                    raw_score=best.score,
                    weighted_score=weighted_score,
                    coverage=best.coverage,
                    members=best.members,
                    rationale=best.rationale,
                    weight=self.weights[strategy.name],
                    tags=best.tags,
                    neural_score=neural_score,
                )
            )
            recommendation_features.append(neural_features)

        ranked_pairs = sorted(
            zip(all_recommendations, recommendation_features),
            key=lambda item: item[0].weighted_score,
            reverse=True,
        )
        all_recommendations = [item[0] for item in ranked_pairs]
        recommendation_features = [item[1] for item in ranked_pairs]
        strong_recommendations = tuple(item for item in all_recommendations if item.weighted_score >= minimum_confidence)
        selected_recommendations = strong_recommendations or tuple(all_recommendations[: min(3, len(all_recommendations))])
        risk_advice = build_risk_advice(
            [item.to_dict() for item in selected_recommendations],
            policy=self.risk_policy,
            cumulative_result=float(self.runtime_metrics["cumulative_top_result_units"]),
        )

        statistics["signal_summary"] = {
            "minimum_confidence": round(minimum_confidence, 4),
            "strong_signal_count": len(strong_recommendations),
            "selected_signal_count": len(selected_recommendations),
            "active_strategy_count": len(active_strategies),
            "configured_strategy_count": len(self.strategies),
        }
        statistics["neural_network"] = self._neural_summary()
        statistics["risk_advice"] = risk_advice

        if track_feedback:
            self._pending_feedback = [
                {
                    "strategy": recommendation.strategy,
                    "members": recommendation.members,
                    "coverage": recommendation.coverage,
                    "weighted_score": recommendation.weighted_score,
                    "rank": rank,
                    "label": recommendation.label,
                    "category": recommendation.category,
                    "weight": recommendation.weight,
                    "neural_score": recommendation.neural_score,
                    "neural_features": neural_features,
                    "members_display": [display_number(number) for number in recommendation.members],
                    "history_snapshot": list(history_snapshot),
                    "risk_advice": dict(risk_advice),
                }
                for rank, (recommendation, neural_features) in enumerate(zip(all_recommendations, recommendation_features))
            ]
            self._append_decision_log(
                selected_recommendations,
                history_snapshot=history_snapshot,
                minimum_confidence=minimum_confidence,
                risk_advice=risk_advice,
            )

        processing_ms = (perf_counter() - started) * 1000
        self._register_processing_time(processing_ms)
        self._touch()
        if track_feedback:
            self._auto_save()

        return AnalysisReport.now(
            name=self.name,
            version=__version__,
            variant=self.variant,
            history_size=len(numbers),
            processing_ms=processing_ms,
            recommendations=selected_recommendations,
            strategies=tuple(strategy_results),
            statistics=statistics,
            learning_state=self._learning_state(),
            disclaimer=(
                "PUSH AI is a local statistical signal engine. Roulette remains a random game with house edge, "
                "so predictions must be treated as analytical support, not as guaranteed profit."
            ),
        )

    def _register_processing_time(self, processing_ms: float) -> None:
        recent = self.runtime_metrics["recent_processing_ms"]
        recent.append(round(processing_ms, 4))
        if len(recent) > 200:
            del recent[:-200]

        self.runtime_metrics["analysis_count"] += 1
        self.runtime_metrics["last_processing_ms"] = round(processing_ms, 4)
        self.runtime_metrics["max_processing_ms"] = round(
            max(float(self.runtime_metrics["max_processing_ms"]), processing_ms),
            4,
        )

        total = float(self.runtime_metrics["average_processing_ms"]) * (int(self.runtime_metrics["analysis_count"]) - 1)
        self.runtime_metrics["average_processing_ms"] = round(
            (total + processing_ms) / int(self.runtime_metrics["analysis_count"]),
            4,
        )

    def _strategy_dashboard_rows(self) -> list[dict[str, Any]]:
        rows = []
        for strategy in self.strategies:
            metrics = self.metrics[strategy.name]
            evaluations = int(metrics["evaluations"])
            hits = int(metrics["hits"])
            avg_coverage = (float(metrics["coverage_sum"]) / evaluations) if evaluations else 0.0
            rows.append(
                {
                    "strategy": strategy.name,
                    "category": strategy.category,
                    "weight": round(self.weights[strategy.name], 4),
                    "evaluations": evaluations,
                    "hits": hits,
                    "hit_rate": self._safe_divide(hits, evaluations),
                    "avg_coverage": round(avg_coverage, 4),
                    "last_delta": round(float(metrics["last_delta"]), 4),
                }
            )
        rows.sort(key=lambda item: (item["hit_rate"], item["weight"]), reverse=True)
        return rows

    def _calibration_summary(self) -> dict[str, Any]:
        overall_rows = []
        for label, bucket in self.calibration["overall"].items():
            count = int(bucket["count"])
            hits = int(bucket["hits"])
            hit_rate = self._safe_divide(hits, count)
            overall_rows.append(
                {
                    "bucket": label,
                    "count": count,
                    "hits": hits,
                    "hit_rate": hit_rate,
                    "expected_midpoint": round(_bucket_midpoint(label), 4),
                    "delta": round(hit_rate - _bucket_midpoint(label), 4) if count else 0.0,
                }
            )

        strategy_rows = []
        for strategy_name, buckets in self.calibration["strategies"].items():
            total_count = sum(int(bucket["count"]) for bucket in buckets.values())
            total_hits = sum(int(bucket["hits"]) for bucket in buckets.values())
            strategy_rows.append(
                {
                    "strategy": strategy_name,
                    "count": total_count,
                    "hits": total_hits,
                    "hit_rate": self._safe_divide(total_hits, total_count),
                    "buckets": [
                        {
                            "bucket": label,
                            "count": int(bucket["count"]),
                            "hits": int(bucket["hits"]),
                            "hit_rate": self._safe_divide(int(bucket["hits"]), int(bucket["count"])),
                        }
                        for label, bucket in buckets.items()
                    ],
                }
            )

        return {"overall": overall_rows, "strategies": strategy_rows}

    def _update_calibration(self, *, strategy_name: str, confidence: float, hit: bool) -> None:
        label = _bucket_label(confidence)
        self.calibration["overall"][label]["count"] += 1
        self.calibration["overall"][label]["hits"] += int(hit)
        self.calibration["strategies"][strategy_name][label]["count"] += 1
        self.calibration["strategies"][strategy_name][label]["hits"] += int(hit)

    def _learning_state(self) -> dict[str, Any]:
        state: dict[str, Any] = {}
        for strategy in self.strategies:
            metrics = self.metrics[strategy.name]
            evaluations = int(metrics["evaluations"])
            hits = int(metrics["hits"])
            hit_rate = round(hits / evaluations, 4) if evaluations else 0.0
            neural_summary = self.strategy_networks[strategy.name].summary()
            state[strategy.name] = {
                "weight": round(self.weights[strategy.name], 4),
                "evaluations": evaluations,
                "hits": hits,
                "hit_rate": hit_rate,
                "avg_coverage": round((float(metrics["coverage_sum"]) / evaluations), 4) if evaluations else 0.0,
                "last_delta": round(float(metrics["last_delta"]), 4),
                "neural_training_steps": int(neural_summary["training_steps"]),
                "neural_last_prediction": round(float(neural_summary["last_prediction"]), 4),
                "neural_last_loss": round(float(neural_summary["last_loss"]), 4),
            }
        return state

    def _runtime_summary(self) -> dict[str, Any]:
        recent = list(self.runtime_metrics["recent_processing_ms"])
        p95 = 0.0
        if len(recent) >= 2:
            p95 = round(quantiles(recent, n=20, method="inclusive")[-1], 4)
        elif recent:
            p95 = round(recent[0], 4)

        return {
            "analysis_count": int(self.runtime_metrics["analysis_count"]),
            "spins_recorded": int(self.runtime_metrics["spins_recorded"]),
            "last_processing_ms": round(float(self.runtime_metrics["last_processing_ms"]), 4),
            "average_processing_ms": round(float(self.runtime_metrics["average_processing_ms"]), 4),
            "max_processing_ms": round(float(self.runtime_metrics["max_processing_ms"]), 4),
            "p95_processing_ms": p95,
            "recent_processing_ms": recent[-20:],
            "top_prediction_evaluations": int(self.runtime_metrics["top_prediction_evaluations"]),
            "top_prediction_hits": int(self.runtime_metrics["top_prediction_hits"]),
            "last_top_strategy": self.runtime_metrics["last_top_strategy"],
            "cumulative_top_result_units": round(float(self.runtime_metrics["cumulative_top_result_units"]), 4),
        }

    def _serialize_state(self) -> dict[str, Any]:
        return {
            "table_id": self.table_id,
            "name": self.name,
            "variant": self.variant,
            "storage_backend": self.store.backend_name,
            "max_history": self.max_history,
            "learning_rate": self.learning_rate,
            "strategy_selection_mode": self.strategy_selection_mode,
            "max_active_strategies": self.max_active_strategies,
            "hybrid_model_enabled": self.hybrid_model_enabled,
            "neural_network_enabled": self.neural_network_enabled,
            "max_confidence_cap": self.max_confidence_cap,
            "risk_policy": self.risk_policy,
            "dataset_path": self.dataset_path,
            "dataset_recording": self.dataset_recording,
            "plugin_directories": self.plugin_directories,
            "history": list(self.history),
            "weights": self.weights,
            "metrics": self.metrics,
            "pending_feedback": [
                {
                    **item,
                    "members": list(item["members"]),
                    "neural_features": list(item.get("neural_features", [])),
                }
                for item in self._pending_feedback
            ],
            "runtime_metrics": self.runtime_metrics,
            "calibration": self.calibration,
            "promotion_history": self.promotion_history,
            "decision_log": self.decision_log,
            "strategy_networks": {
                strategy_name: network.to_payload()
                for strategy_name, network in self.strategy_networks.items()
            },
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def _restore_from_payload(self, payload: dict[str, Any]) -> None:
        self.table_id = self.store.normalize_table_id(payload.get("table_id", self.table_id))
        self.max_history = int(payload.get("max_history", self.max_history))
        self.learning_rate = float(payload.get("learning_rate", self.learning_rate))
        self.variant = normalize_variant(payload.get("variant", self.variant))
        self.strategy_selection_mode = payload.get("strategy_selection_mode", self.strategy_selection_mode)
        self.max_active_strategies = max(int(payload.get("max_active_strategies", self.max_active_strategies)), 1)
        self.hybrid_model_enabled = bool(payload.get("hybrid_model_enabled", self.hybrid_model_enabled))
        self.neural_network_enabled = bool(payload.get("neural_network_enabled", self.neural_network_enabled))
        self.max_confidence_cap = clamp(float(payload.get("max_confidence_cap", self.max_confidence_cap)), 0.5, 0.99)
        self.risk_policy = normalize_risk_policy(payload.get("risk_policy", self.risk_policy))
        self.dataset_path = payload.get("dataset_path", self.dataset_path)
        self.dataset_recording = bool(payload.get("dataset_recording", self.dataset_recording) and self.dataset_path)
        self.dataset_recorder = JsonlDatasetRecorder(self.dataset_path) if self.dataset_recording and self.dataset_path else None
        self.plugin_directories = [str(path) for path in payload.get("plugin_directories", self.plugin_directories)]
        for strategy in load_plugin_strategies(self.plugin_directories):
            if any(existing.name == strategy.name for existing in self.strategies):
                continue
            self.register_strategy(strategy)
        self.history = deque(validate_numbers(payload.get("history", []), variant=self.variant), maxlen=self.max_history)
        self.weights = {
            strategy.name: float(payload.get("weights", {}).get(strategy.name, 1.0))
            for strategy in self.strategies
        }
        stored_networks = payload.get("strategy_networks", {})
        self.strategy_networks = {
            strategy.name: TinyStrategyNetwork.from_payload(
                stored_networks.get(strategy.name),
                fallback=self._fresh_strategy_network(strategy.name),
            )
            for strategy in self.strategies
        }
        for network in self.strategy_networks.values():
            network.set_learning_rate(self._network_learning_rate())
        self.metrics = {
            strategy.name: {
                "evaluations": int(payload.get("metrics", {}).get(strategy.name, {}).get("evaluations", 0)),
                "hits": int(payload.get("metrics", {}).get(strategy.name, {}).get("hits", 0)),
                "last_delta": float(payload.get("metrics", {}).get(strategy.name, {}).get("last_delta", 0.0)),
                "coverage_sum": float(payload.get("metrics", {}).get(strategy.name, {}).get("coverage_sum", 0.0)),
            }
            for strategy in self.strategies
        }
        self._pending_feedback = [
            {
                **item,
                "members": tuple(item.get("members", ())),
                "coverage": float(item.get("coverage", 0.0)),
                "weighted_score": float(item.get("weighted_score", 0.0)),
                "rank": int(item.get("rank", 0)),
                "neural_features": [float(value) for value in item.get("neural_features", [])],
                "neural_score": float(item["neural_score"]) if item.get("neural_score") is not None else None,
            }
            for item in payload.get("pending_feedback", [])
        ]
        self.runtime_metrics = self._normalize_runtime_metrics(payload.get("runtime_metrics", {}))
        self.calibration = self._normalize_calibration(payload.get("calibration", {}))
        self.promotion_history = self._normalize_promotion_history(payload.get("promotion_history", []))
        self.decision_log = self._normalize_decision_log(payload.get("decision_log", []))
        self.created_at = payload.get("created_at", _utcnow())
        self.updated_at = payload.get("updated_at", self.created_at)
        self.runtime_metrics["spins_recorded"] = len(self.history)

    def _normalize_runtime_metrics(self, payload: dict[str, Any]) -> dict[str, Any]:
        base = self._empty_runtime_metrics()
        base["analysis_count"] = int(payload.get("analysis_count", 0))
        base["spins_recorded"] = int(payload.get("spins_recorded", 0))
        base["last_processing_ms"] = float(payload.get("last_processing_ms", 0.0))
        base["average_processing_ms"] = float(payload.get("average_processing_ms", 0.0))
        base["max_processing_ms"] = float(payload.get("max_processing_ms", 0.0))
        base["recent_processing_ms"] = [float(item) for item in payload.get("recent_processing_ms", [])][-200:]
        base["top_prediction_evaluations"] = int(payload.get("top_prediction_evaluations", 0))
        base["top_prediction_hits"] = int(payload.get("top_prediction_hits", 0))
        base["last_top_strategy"] = payload.get("last_top_strategy")
        base["cumulative_top_result_units"] = float(payload.get("cumulative_top_result_units", 0.0))
        strategy_processing = {}
        for strategy_name, stats in payload.get("strategy_processing", {}).items():
            strategy_processing[strategy_name] = {
                "count": int(stats.get("count", 0)),
                "average_ms": float(stats.get("average_ms", 0.0)),
                "max_ms": float(stats.get("max_ms", 0.0)),
                "recent_ms": [float(item) for item in stats.get("recent_ms", [])][-80:],
            }
        base["strategy_processing"] = strategy_processing
        return base

    def _normalize_calibration(self, payload: dict[str, Any]) -> dict[str, Any]:
        calibration = self._empty_calibration()
        overall_payload = payload.get("overall", {})
        for label in calibration["overall"]:
            calibration["overall"][label]["count"] = int(overall_payload.get(label, {}).get("count", 0))
            calibration["overall"][label]["hits"] = int(overall_payload.get(label, {}).get("hits", 0))

        strategy_payload = payload.get("strategies", {})
        for strategy in self.strategies:
            source = strategy_payload.get(strategy.name, {})
            for label in calibration["strategies"][strategy.name]:
                calibration["strategies"][strategy.name][label]["count"] = int(source.get(label, {}).get("count", 0))
                calibration["strategies"][strategy.name][label]["hits"] = int(source.get(label, {}).get("hits", 0))
        return calibration

    def _normalize_promotion_history(self, payload: Any) -> list[dict[str, Any]]:
        if not isinstance(payload, list):
            return []

        normalized: list[dict[str, Any]] = []
        for item in payload[-24:]:
            if not isinstance(item, Mapping):
                continue
            decision = str(item.get("decision", "hold"))
            normalized.append(
                {
                    "recorded_at": str(item.get("recorded_at", _utcnow())),
                    "table_id": self.store.normalize_table_id(str(item.get("table_id", self.table_id))),
                    "requested_mode": str(item.get("requested_mode", "auto")),
                    "selected_mode": str(item.get("selected_mode", "replay")),
                    "decision": decision,
                    "promote": bool(item.get("promote", decision == "promote")),
                    "score": round(float(item.get("score", 0.0)), 1),
                    "confidence": str(item.get("confidence", "low")),
                    "validation_strength": str(item.get("validation_strength", "exploratory")),
                    "semaphore": str(item.get("semaphore", _promotion_semaphore(decision))),
                    "history_size": int(item.get("history_size", 0)),
                    "validation_rounds": int(item.get("validation_rounds", 0)),
                    "top_hit_rate_delta": round(float(item.get("top_hit_rate_delta", 0.0)), 4),
                    "top_edge_delta": round(float(item.get("top_edge_delta", 0.0)), 4),
                    "top_calibration_error_delta": round(float(item.get("top_calibration_error_delta", 0.0)), 4),
                    "applied": bool(item.get("applied", False)),
                    "reason": str(item.get("reason", "")),
                    "reasons": [str(reason) for reason in item.get("reasons", [])[:4]],
                }
            )
        return normalized

    def _normalize_decision_log(self, payload: Any) -> list[dict[str, Any]]:
        if not isinstance(payload, list):
            return []
        normalized: list[dict[str, Any]] = []
        for item in payload[-200:]:
            if not isinstance(item, Mapping):
                continue
            normalized.append(
                {
                    "recorded_at": str(item.get("recorded_at", _utcnow())),
                    "table_id": self.store.normalize_table_id(str(item.get("table_id", self.table_id))),
                    "variant": str(item.get("variant", self.variant)),
                    "history_size": int(item.get("history_size", 0)),
                    "minimum_confidence": round(float(item.get("minimum_confidence", 0.0)), 4),
                    "top_strategy": item.get("top_strategy"),
                    "top_label": item.get("top_label"),
                    "top_confidence": round(float(item.get("top_confidence", 0.0)), 4),
                    "top_coverage": round(float(item.get("top_coverage", 0.0)), 4),
                    "recommendations": list(item.get("recommendations", []))[:5],
                    "risk_advice": dict(item.get("risk_advice", {})),
                }
            )
        return normalized

    def _promotion_summary(self) -> dict[str, Any]:
        history = list(reversed(self.promotion_history[-12:]))
        promote_count = sum(1 for item in self.promotion_history if item["decision"] == "promote")
        review_count = sum(1 for item in self.promotion_history if item["decision"] == "review")
        hold_count = sum(1 for item in self.promotion_history if item["decision"] == "hold")
        applied_count = sum(1 for item in self.promotion_history if item["applied"])
        average_score = round(
            (sum(float(item["score"]) for item in self.promotion_history) / len(self.promotion_history))
            if self.promotion_history
            else 0.0,
            4,
        )
        latest = history[0] if history else None

        return {
            "latest": latest,
            "history": history,
            "summary": {
                "count": len(self.promotion_history),
                "promote_count": promote_count,
                "review_count": review_count,
                "hold_count": hold_count,
                "applied_count": applied_count,
                "average_score": round(average_score, 4),
            },
        }

    def _empty_runtime_metrics(self) -> dict[str, Any]:
        return {
            "analysis_count": 0,
            "spins_recorded": 0,
            "last_processing_ms": 0.0,
            "average_processing_ms": 0.0,
            "max_processing_ms": 0.0,
            "recent_processing_ms": [],
            "top_prediction_evaluations": 0,
            "top_prediction_hits": 0,
            "last_top_strategy": None,
            "cumulative_top_result_units": 0.0,
            "strategy_processing": {},
        }

    def _empty_bucket_map(self) -> dict[str, dict[str, int]]:
        return {label: {"count": 0, "hits": 0} for label in ("00-09", "10-19", "20-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80-89", "90-99")}

    def _empty_calibration(self) -> dict[str, Any]:
        return {
            "overall": self._empty_bucket_map(),
            "strategies": {
                strategy.name: self._empty_bucket_map()
                for strategy in self.strategies
            },
        }

    def _touch(self) -> None:
        self.updated_at = _utcnow()

    def _auto_save(self) -> None:
        if self.auto_persist:
            self.save_table()

    @staticmethod
    def _safe_divide(numerator: int, denominator: int) -> float:
        if denominator == 0:
            return 0.0
        return round(numerator / denominator, 4)
