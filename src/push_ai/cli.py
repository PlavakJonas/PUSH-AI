from __future__ import annotations

import argparse
import json
from typing import Sequence

from .backtest import run_backtest
from .benchmark import run_latency_benchmark
from .calibrator import calibrate_strategy_weights
from .dataset import split_jsonl_dataset
from .engine import RouletteEngine
from .exporters import export_metrics_csv, export_metrics_json
from .lab import run_laboratory
from .persistence import create_profile_store
from .simulator import run_strategy_simulator


def _parse_numbers(raw: str) -> list[int | str]:
    cleaned = raw.replace(";", ",").replace("|", ",")
    values: list[int | str] = []
    for part in cleaned.split(","):
        item = part.strip()
        if not item:
            continue
        if item == "00":
            values.append(item)
        else:
            values.append(int(item))
    return values


def _print_json(payload: object) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _print_report(report_payload: dict[str, object]) -> None:
    print(f"{report_payload['name']} | history={report_payload['history_size']} | latency={report_payload['processing_ms']}ms")
    print("Top recommendations:")
    for recommendation in report_payload["recommendations"]:
        print(
            f"  - {recommendation['strategy']}: {recommendation['label']} "
            f"(confidence={recommendation['confidence']} coverage={recommendation['coverage']})"
        )


def _add_store_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--store-backend", choices=("json", "sqlite"), default="json")
    parser.add_argument("--store-path", default=None, help="Directory for JSON store or file/path for SQLite store")
    parser.add_argument("--table-id", default="default")


def _add_engine_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--variant", choices=("european", "american"), default="european")
    parser.add_argument("--plugin-dir", action="append", default=[], help="Directory containing third-party strategy plugins")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PUSH AI local roulette engine")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Analyze a spin history")
    analyze.add_argument("--numbers", required=True, help="Comma-separated roulette history. Use 00 for american double zero.")
    analyze.add_argument("--minimum-confidence", type=float, default=0.55)
    analyze.add_argument("--json", action="store_true", help="Emit JSON")
    _add_engine_arguments(analyze)

    backtest = subparsers.add_parser("backtest", help="Run a quick historical replay")
    backtest.add_argument("--numbers", required=True, help="Comma-separated roulette history")
    backtest.add_argument("--burn-in", type=int, default=12)
    backtest.add_argument("--minimum-confidence", type=float, default=0.0)
    backtest.add_argument("--json", action="store_true", help="Emit JSON")
    _add_engine_arguments(backtest)

    calibrate = subparsers.add_parser("calibrate", help="Run the historical calibrator and suggest weights")
    calibrate.add_argument("--numbers", required=False, help="Comma-separated roulette history. If omitted, uses the stored table history")
    calibrate.add_argument("--burn-in", type=int, default=24)
    calibrate.add_argument("--minimum-confidence", type=float, default=0.0)
    calibrate.add_argument("--epochs", type=int, default=2)
    calibrate.add_argument("--validation-mode", choices=("auto", "replay", "holdout", "walk_forward"), default="auto")
    calibrate.add_argument("--holdout-ratio", type=float, default=0.3)
    calibrate.add_argument("--walk-forward-window", type=int, default=12)
    calibrate.add_argument("--apply", action="store_true", help="Apply suggested weights to the selected table profile")
    calibrate.add_argument("--json", action="store_true", help="Emit JSON")
    _add_store_arguments(calibrate)
    _add_engine_arguments(calibrate)

    benchmark = subparsers.add_parser("benchmark", help="Benchmark per-strategy latency")
    benchmark.add_argument("--numbers", required=True, help="Comma-separated roulette history")
    benchmark.add_argument("--repeats", type=int, default=20)
    benchmark.add_argument("--json", action="store_true", help="Emit JSON")
    _add_engine_arguments(benchmark)

    simulate = subparsers.add_parser("simulate", help="Replay strategies against a random baseline")
    simulate.add_argument("--numbers", required=True, help="Comma-separated roulette history")
    simulate.add_argument("--burn-in", type=int, default=12)
    simulate.add_argument("--minimum-confidence", type=float, default=0.0)
    simulate.add_argument("--random-trials", type=int, default=32)
    simulate.add_argument("--json", action="store_true", help="Emit JSON")
    _add_engine_arguments(simulate)

    lab_run = subparsers.add_parser("lab-run", help="Run laboratory parameter experiments")
    lab_run.add_argument("--numbers", required=True, help="Comma-separated roulette history")
    lab_run.add_argument("--burn-in", type=int, default=12)
    lab_run.add_argument("--json", action="store_true", help="Emit JSON")
    _add_engine_arguments(lab_run)

    export_metrics = subparsers.add_parser("export-metrics", help="Export metrics from a stored table profile")
    export_metrics.add_argument("--format", choices=("json", "csv"), default="json")
    _add_store_arguments(export_metrics)
    _add_engine_arguments(export_metrics)

    split_dataset = subparsers.add_parser("split-dataset", help="Split a recorded JSONL dataset into train and validation files")
    split_dataset.add_argument("--input-path", required=True)
    split_dataset.add_argument("--train-path", required=True)
    split_dataset.add_argument("--validation-path", required=True)
    split_dataset.add_argument("--train-ratio", type=float, default=0.8)
    split_dataset.add_argument("--json", action="store_true", help="Emit JSON")

    serve = subparsers.add_parser("serve", help="Start the local HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    _add_store_arguments(serve)
    _add_engine_arguments(serve)

    return parser


def _build_engine(args, *, store=None, auto_persist: bool = False) -> RouletteEngine:
    return RouletteEngine(
        auto_persist=auto_persist,
        store=store or create_profile_store("json"),
        table_id=getattr(args, "table_id", "cli"),
        variant=args.variant,
        plugin_directories=args.plugin_dir,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "analyze":
        engine = _build_engine(args, auto_persist=False)
        report = engine.analyze(_parse_numbers(args.numbers), minimum_confidence=args.minimum_confidence).to_dict()
        if args.json:
            _print_json(report)
        else:
            _print_report(report)
        return 0

    if args.command == "backtest":
        payload = run_backtest(
            _parse_numbers(args.numbers),
            burn_in=args.burn_in,
            minimum_confidence=args.minimum_confidence,
            variant=args.variant,
        )
        if args.json:
            _print_json(payload)
        else:
            print(f"PUSH AI backtest | variant={payload['variant']} | rounds={payload['total_rounds']} | strategies={len(payload['strategies'])}")
            for strategy in payload["strategies"]:
                print(
                    f"  - {strategy['strategy']}: hit_rate={strategy['hit_rate']} "
                    f"edge_vs_coverage={strategy['edge_vs_coverage']}"
                )
        return 0

    if args.command == "calibrate":
        store = create_profile_store(args.store_backend, path=args.store_path)
        engine = _build_engine(args, store=store, auto_persist=args.apply)
        source_numbers = _parse_numbers(args.numbers) if args.numbers else list(engine.history)
        if not source_numbers:
            raise SystemExit("Provide --numbers or use a stored table profile with existing history.")

        payload = calibrate_strategy_weights(
            source_numbers,
            burn_in=args.burn_in,
            minimum_confidence=args.minimum_confidence,
            epochs=args.epochs,
            initial_weights=engine.weights,
            validation_mode=args.validation_mode,
            holdout_ratio=args.holdout_ratio,
            walk_forward_window=args.walk_forward_window,
            variant=args.variant,
        )
        if args.apply:
            payload["applied_weights"] = engine.set_strategy_weights(payload["suggested_weights"], persist=True)
        payload["promotion_entry"] = engine.record_promotion_result(payload, applied=args.apply, persist=True)

        if args.json:
            _print_json(payload)
        else:
            print(
                f"PUSH AI calibration | mode={payload['validation_mode']} | promotion={payload['promotion']['decision']} "
                f"| score={payload['promotion']['score']} | rounds={payload['final_summary']['rounds']} "
                f"| avg_latency={payload['final_summary']['processing']['average_processing_ms']}ms"
            )
            print("Suggested weights:")
            for strategy_name, weight in payload["suggested_weights"].items():
                print(f"  - {strategy_name}: {weight}")
        return 0

    if args.command == "benchmark":
        payload = run_latency_benchmark(_parse_numbers(args.numbers), variant=args.variant, repeats=args.repeats)
        if args.json:
            _print_json(payload)
        else:
            print(f"PUSH AI benchmark | variant={payload['variant']} | repeats={payload['repeats']}")
            for row in payload["strategies"]:
                print(f"  - {row['strategy']}: avg={row['average_ms']}ms p95={row['p95_ms']}ms max={row['max_ms']}ms")
        return 0

    if args.command == "simulate":
        payload = run_strategy_simulator(
            _parse_numbers(args.numbers),
            burn_in=args.burn_in,
            minimum_confidence=args.minimum_confidence,
            variant=args.variant,
            random_trials=args.random_trials,
        )
        if args.json:
            _print_json(payload)
        else:
            print(
                f"PUSH AI simulator | variant={payload['variant']} | top_uplift={payload['top_recommendation']['uplift_vs_random']}"
            )
            for row in payload["strategies"][:5]:
                print(
                    f"  - {row['strategy']}: hit_rate={row['hit_rate']} "
                    f"baseline={row['random_baseline_hit_rate']} uplift={row['uplift_vs_random']}"
                )
        return 0

    if args.command == "lab-run":
        payload = run_laboratory(_parse_numbers(args.numbers), variant=args.variant, burn_in=args.burn_in)
        if args.json:
            _print_json(payload)
        else:
            best = payload["best"]
            print(
                f"PUSH AI laboratory | variant={payload['variant']} | best_score={best['score']} "
                f"| threshold={best['threshold']} | hybrid={best['hybrid_model_enabled']} | mode={best['strategy_selection_mode']}"
            )
        return 0

    if args.command == "export-metrics":
        store = create_profile_store(args.store_backend, path=args.store_path)
        engine = _build_engine(args, store=store, auto_persist=False)
        metrics = engine.dashboard_metrics()
        if args.format == "csv":
            print(export_metrics_csv(metrics))
        else:
            print(export_metrics_json(metrics))
        return 0

    if args.command == "split-dataset":
        payload = split_jsonl_dataset(
            args.input_path,
            train_path=args.train_path,
            validation_path=args.validation_path,
            train_ratio=args.train_ratio,
        )
        if args.json:
            _print_json(payload)
        else:
            print(
                f"PUSH AI dataset split | total={payload['total_records']} | train={payload['train_records']} "
                f"| validation={payload['validation_records']}"
            )
        return 0

    if args.command == "serve":
        try:
            import uvicorn
        except ImportError as exc:
            raise SystemExit("Install API extras first: pip install .[api]") from exc

        from .api import create_app

        engine = RouletteEngine(
            store=create_profile_store(args.store_backend, path=args.store_path),
            table_id=args.table_id,
            variant=args.variant,
            plugin_directories=args.plugin_dir,
        )
        uvicorn.run(create_app(engine), host=args.host, port=args.port)
        return 0

    parser.error("Unknown command")
    return 1
