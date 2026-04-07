from __future__ import annotations

from pathlib import Path

from push_ai import (
    RouletteEngine,
    SQLiteTableProfileStore,
    TableProfileStore,
    calibrate_strategy_weights,
    run_backtest,
    run_laboratory,
    run_latency_benchmark,
    run_strategy_simulator,
)
from push_ai.dataset import split_jsonl_dataset
from push_ai.models import BetCandidate, StrategyResult
from push_ai.strategies import BaseStrategy


class AlwaysZeroStrategy(BaseStrategy):
    name = "always_zero"
    category = "single"
    window = 1

    def analyze(self, history, statistics, weight):
        candidate = BetCandidate(
            key="zero",
            label="Zero",
            members=(0,),
            score=0.62,
            coverage=1 / 37,
            rationale="Test strategy",
            tags=("test",),
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


def test_analyze_returns_ranked_recommendations(tmp_path):
    engine = RouletteEngine(store=TableProfileStore(tmp_path))
    report = engine.analyze([32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13], minimum_confidence=0.0)

    assert report.history_size == 12
    assert len(report.recommendations) >= 3
    scores = [item.weighted_score for item in report.recommendations]
    assert scores == sorted(scores, reverse=True)


def test_stateful_learning_updates_after_feedback(tmp_path):
    engine = RouletteEngine(store=TableProfileStore(tmp_path))
    engine.seed([32, 15, 19, 4, 21, 2, 25, 17, 34, 6], replace=True)
    report = engine.analyze_current(minimum_confidence=0.0)
    before = engine.snapshot_state()["learning"]

    engine.record_spin(report.recommendations[0].members[0])
    after = engine.snapshot_state()["learning"]

    assert after[report.recommendations[0].strategy]["evaluations"] == before[report.recommendations[0].strategy]["evaluations"] + 1
    assert engine.dashboard_metrics()["calibration"]["overall"]


def test_custom_strategy_registration(tmp_path):
    engine = RouletteEngine(strategies=[], store=TableProfileStore(tmp_path))
    engine.register_strategy(AlwaysZeroStrategy())
    report = engine.analyze([1, 2, 3, 4, 5], minimum_confidence=0.0)

    assert report.recommendations[0].strategy == "always_zero"
    assert report.recommendations[0].members == (0,)


def test_profile_persistence_roundtrip(tmp_path):
    store = TableProfileStore(tmp_path)
    engine = RouletteEngine(store=store, table_id="Mesa Principal")
    engine.seed([32, 15, 19, 4, 21, 2], replace=True)
    report = engine.analyze_current(minimum_confidence=0.0)
    engine.record_spin(report.recommendations[0].members[0])
    engine.record_promotion_result(
        {
            "requested_validation_mode": "auto",
            "validation_mode": "holdout",
            "history_size": 12,
            "final_summary": {"rounds": 4},
            "mode_selection": {"reason": "Test selection"},
            "promotion": {
                "decision": "review",
                "promote": False,
                "score": 66.2,
                "confidence": "medium",
                "validation_strength": "moderate",
                "metrics": {
                    "validation_rounds": 4,
                    "top_hit_rate_delta": 0.0,
                    "top_edge_delta": 0.0,
                    "top_calibration_error_delta": 0.08,
                },
                "reasons": ["Synthetic test result."],
            },
        },
        applied=False,
        persist=True,
    )
    saved = engine.save_table()

    reloaded = RouletteEngine(store=store, table_id="mesa-principal")
    snapshot = reloaded.snapshot_state()

    assert saved["table_id"] == "mesa-principal"
    assert snapshot["table_id"] == "mesa-principal"
    assert snapshot["history_size"] == 7
    assert snapshot["learning"][report.recommendations[0].strategy]["evaluations"] >= 1
    assert snapshot["promotion"]["latest"]["decision"] == "review"
    assert snapshot["promotion"]["summary"]["count"] == 1


def test_neural_network_trains_and_persists(tmp_path):
    store = TableProfileStore(tmp_path)
    engine = RouletteEngine(store=store, table_id="Mesa Neural")
    engine.seed([32, 15, 19, 4, 21, 2, 25, 17, 34, 6], replace=True)
    report = engine.analyze_current(minimum_confidence=0.0)
    top_strategy = report.recommendations[0].strategy

    assert report.recommendations[0].neural_score is not None

    engine.record_spin(report.recommendations[0].members[0])
    snapshot = engine.snapshot_state()

    assert snapshot["neural_network"]["enabled"] is True
    assert snapshot["learning"][top_strategy]["neural_training_steps"] >= 1

    reloaded = RouletteEngine(store=store, table_id="mesa-neural")
    reloaded_snapshot = reloaded.snapshot_state()

    assert reloaded_snapshot["learning"][top_strategy]["neural_training_steps"] >= 1


def test_sqlite_profile_store_roundtrip(tmp_path):
    store = SQLiteTableProfileStore(tmp_path / "push_ai_profiles.db")
    engine = RouletteEngine(store=store, table_id="Mesa SQLite")
    engine.seed([32, 15, 19, 4, 21, 2], replace=True)
    engine.save_table()

    reloaded = RouletteEngine(store=store, table_id="mesa-sqlite")
    snapshot = reloaded.snapshot_state()

    assert snapshot["table_id"] == "mesa-sqlite"
    assert snapshot["history_size"] == 6
    assert snapshot["profile"]["storage_backend"] == "sqlite"


def test_holdout_calibrator_returns_validation_summary():
    payload = calibrate_strategy_weights(
        [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24, 16, 33, 1, 20, 14, 31],
        burn_in=8,
        epochs=2,
        validation_mode="holdout",
    )

    assert payload["suggested_weights"]
    assert payload["validation_mode"] == "holdout"
    assert payload["training"]["passes"]
    assert payload["validation"]["suggested"]["rounds"] > 0
    assert "overall_top" in payload["validation"]["comparison"]
    assert "final_summary" in payload
    assert payload["promotion"]["decision"] in {"promote", "review", "hold"}


def test_walk_forward_calibrator_returns_folds():
    payload = calibrate_strategy_weights(
        [
            32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10,
            5, 24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26,
        ],
        burn_in=8,
        epochs=2,
        validation_mode="walk_forward",
        walk_forward_window=6,
    )

    assert payload["validation_mode"] == "walk_forward"
    assert payload["folds"]
    assert payload["final_summary"]["rounds"] >= 6
    assert "overall_top" in payload["validation"]["comparison"]
    assert payload["promotion"]["metrics"]["folds_analyzed"] >= 1


def test_auto_calibrator_selects_replay_for_short_history():
    payload = calibrate_strategy_weights(
        [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11],
        burn_in=8,
        epochs=2,
        validation_mode="auto",
    )

    assert payload["requested_validation_mode"] == "auto"
    assert payload["validation_mode"] == "replay"
    assert payload["mode_selection"]["automatic"] is True
    assert payload["promotion"]["decision"] == "hold"
    assert payload["promotion"]["promote"] is False


def test_auto_calibrator_selects_holdout_for_medium_history():
    payload = calibrate_strategy_weights(
        [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24, 16, 33, 1, 20, 14, 31],
        burn_in=8,
        epochs=2,
        validation_mode="auto",
    )

    assert payload["validation_mode"] == "holdout"
    assert payload["mode_selection"]["recommended_mode"] == "holdout"
    assert payload["promotion"]["score"] > 0


def test_auto_calibrator_selects_walk_forward_for_long_history():
    payload = calibrate_strategy_weights(
        [
            32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10,
            5, 24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26,
        ],
        burn_in=8,
        epochs=2,
        validation_mode="auto",
        walk_forward_window=6,
    )

    assert payload["validation_mode"] == "walk_forward"
    assert payload["mode_selection"]["selected_mode"] == "walk_forward"
    assert payload["promotion"]["metrics"]["folds_analyzed"] >= 1


def test_backtest_returns_strategy_metrics():
    payload = run_backtest(
        [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24],
        burn_in=8,
        minimum_confidence=0.0,
    )

    assert payload["total_rounds"] == 12
    assert payload["strategies"]
    assert "learning_state" in payload


def test_american_variant_accepts_double_zero(tmp_path):
    engine = RouletteEngine(store=TableProfileStore(tmp_path), variant="american")
    report = engine.analyze([0, "00", 32, 15, 19, 4, 21], minimum_confidence=0.0)

    assert report.variant == "american"
    assert report.history_size == 7


def test_plugin_strategy_loading(tmp_path):
    plugin_dir = tmp_path / "plugins"
    plugin_dir.mkdir()
    plugin_file = plugin_dir / "triple_zero.py"
    plugin_file.write_text(
        """
from push_ai.models import BetCandidate, StrategyResult
from push_ai.strategies import BaseStrategy

class TripleZeroStrategy(BaseStrategy):
    name = "triple_zero"
    category = "special"
    window = 1

    def analyze(self, history, statistics, weight):
        candidate = BetCandidate(
            key="zero_pack",
            label="Zero Pack",
            members=(0,),
            score=0.61,
            coverage=1 / 37,
            rationale="Plugin strategy test.",
            tags=("plugin",),
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))

STRATEGIES = [TripleZeroStrategy()]
""",
        encoding="utf-8",
    )

    engine = RouletteEngine(store=TableProfileStore(tmp_path), plugin_directories=[str(plugin_dir)])
    report = engine.analyze([1, 2, 3, 4, 5], minimum_confidence=0.0)

    assert any(item.strategy == "triple_zero" for item in report.recommendations)


def test_dataset_recorder_and_split(tmp_path):
    dataset_path = tmp_path / "datasets" / "mesa.jsonl"
    engine = RouletteEngine(
        store=TableProfileStore(tmp_path),
        dataset_path=str(dataset_path),
        dataset_recording=True,
    )
    engine.seed([32, 15, 19, 4, 21, 2, 25, 17], replace=True)
    engine.analyze_current(minimum_confidence=0.0)
    engine.record_spin(34)

    assert dataset_path.exists()
    split_payload = split_jsonl_dataset(
        dataset_path,
        train_path=tmp_path / "datasets" / "train.jsonl",
        validation_path=tmp_path / "datasets" / "validation.jsonl",
        train_ratio=0.8,
    )
    assert split_payload["total_records"] >= 1


def test_benchmark_simulator_and_lab_modules():
    numbers = [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24]
    benchmark = run_latency_benchmark(numbers, repeats=3)
    simulator = run_strategy_simulator(numbers, burn_in=8, random_trials=4)
    lab = run_laboratory(numbers, burn_in=8)

    assert benchmark["strategies"]
    assert simulator["strategies"]
    assert lab["best"] is not None
