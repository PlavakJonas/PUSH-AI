from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from push_ai._version import __version__
from push_ai.api.dashboard import render_dashboard_html
from push_ai.benchmark import run_latency_benchmark
from push_ai.calibrator import calibrate_strategy_weights
from push_ai.dataset import split_jsonl_dataset
from push_ai.engine import RouletteEngine
from push_ai.exporters import export_metrics_csv, export_metrics_json, export_metrics_prometheus
from push_ai.lab import run_laboratory
from push_ai.simulator import run_strategy_simulator


class AnalyzeRequest(BaseModel):
    numbers: list[int | str] = Field(default_factory=list)
    minimum_confidence: float = Field(default=0.55, ge=0.0, le=0.99)


class SeedRequest(BaseModel):
    numbers: list[int | str] = Field(default_factory=list)
    replace: bool = True
    reset_learning: bool = False


class SpinRequest(BaseModel):
    number: int | str
    minimum_confidence: float = Field(default=0.55, ge=0.0, le=0.99)


class ResetRequest(BaseModel):
    keep_learning_state: bool = False


class ProfileLoadRequest(BaseModel):
    table_id: str = Field(min_length=1)
    create: bool = True


class ProfileSaveRequest(BaseModel):
    table_id: str | None = None


class ConfigUpdateRequest(BaseModel):
    variant: str | None = None
    learning_rate: float | None = Field(default=None, gt=0.0)
    max_history: int | None = Field(default=None, ge=16)
    auto_persist: bool | None = None
    strategy_selection_mode: str | None = None
    max_active_strategies: int | None = Field(default=None, ge=1)
    hybrid_model_enabled: bool | None = None
    neural_network_enabled: bool | None = None
    max_confidence_cap: float | None = Field(default=None, ge=0.5, le=0.99)
    dataset_path: str | None = None
    dataset_recording: bool | None = None
    risk_policy: dict[str, object] | None = None


class CalibrationRunRequest(BaseModel):
    numbers: list[int | str] = Field(default_factory=list)
    burn_in: int = Field(default=24, ge=4)
    minimum_confidence: float = Field(default=0.0, ge=0.0, le=0.99)
    epochs: int = Field(default=2, ge=1, le=8)
    validation_mode: str = Field(default="auto")
    holdout_ratio: float = Field(default=0.3, ge=0.1, le=0.5)
    walk_forward_window: int = Field(default=12, ge=2)
    apply: bool = False


class BenchmarkRunRequest(BaseModel):
    numbers: list[int | str] = Field(default_factory=list)
    repeats: int = Field(default=20, ge=1, le=500)


class SimulatorRunRequest(BaseModel):
    numbers: list[int | str] = Field(default_factory=list)
    burn_in: int = Field(default=12, ge=4)
    minimum_confidence: float = Field(default=0.0, ge=0.0, le=0.99)
    random_trials: int = Field(default=32, ge=1, le=500)


class LabRunRequest(BaseModel):
    numbers: list[int | str] = Field(default_factory=list)
    burn_in: int = Field(default=12, ge=4)


class DatasetSplitRequest(BaseModel):
    input_path: str
    train_path: str
    validation_path: str
    train_ratio: float = Field(default=0.8, ge=0.1, le=0.95)


def create_app(engine: RouletteEngine | None = None) -> FastAPI:
    app = FastAPI(
        title="PUSH AI",
        version=__version__,
        summary="Fast local roulette analysis engine",
        description=(
            "PUSH AI exposes a local-first statistical engine that can run as a library or as "
            "an embeddable HTTP service for roulette-oriented projects."
        ),
    )
    app.state.engine = engine or RouletteEngine()

    @app.get("/health")
    async def health(request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        return {
            "name": runtime_engine.name,
            "version": __version__,
            "status": "ok",
            "variant": runtime_engine.variant,
            "table_id": runtime_engine.table_id,
            "history_size": len(runtime_engine.history),
        }

    @app.get("/metrics", response_class=PlainTextResponse)
    async def prometheus_metrics(request: Request) -> str:
        runtime_engine: RouletteEngine = request.app.state.engine
        return export_metrics_prometheus(runtime_engine.dashboard_metrics())

    @app.get("/dashboard", response_class=HTMLResponse)
    async def dashboard() -> str:
        return render_dashboard_html()

    @app.get("/v1/dashboard/metrics")
    async def dashboard_metrics(request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        return runtime_engine.dashboard_metrics()

    @app.get("/v1/metrics/export")
    async def export_metrics(
        request: Request,
        format: str = Query(default="json", pattern="^(json|csv|prometheus)$"),
    ) -> PlainTextResponse:
        runtime_engine: RouletteEngine = request.app.state.engine
        metrics = runtime_engine.dashboard_metrics()
        if format == "csv":
            return PlainTextResponse(export_metrics_csv(metrics), media_type="text/csv")
        if format == "prometheus":
            return PlainTextResponse(export_metrics_prometheus(metrics), media_type="text/plain")
        return PlainTextResponse(export_metrics_json(metrics), media_type="application/json")

    @app.get("/v1/profiles")
    async def profiles(request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        return {
            "active_table_id": runtime_engine.table_id,
            "profiles": runtime_engine.list_tables(),
        }

    @app.post("/v1/profiles/load")
    async def load_profile(payload: ProfileLoadRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        try:
            result = runtime_engine.load_table(payload.table_id, create=payload.create)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            **result,
            "state": runtime_engine.snapshot_state(),
        }

    @app.post("/v1/profiles/save")
    async def save_profile(payload: ProfileSaveRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        try:
            result = runtime_engine.save_table(payload.table_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return result

    @app.get("/v1/config")
    async def config(request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        state = runtime_engine.snapshot_state()
        return {
            "table_id": runtime_engine.table_id,
            "variant": state["variant"],
            "learning_rate": state["learning_rate"],
            "max_history": state["max_history"],
            "auto_persist": state["auto_persist"],
            "strategy_selection_mode": state["strategy_selection_mode"],
            "max_active_strategies": state["max_active_strategies"],
            "hybrid_model_enabled": state["hybrid_model_enabled"],
            "neural_network_enabled": state["neural_network_enabled"],
            "max_confidence_cap": state["max_confidence_cap"],
            "dataset": state["dataset"],
            "risk_policy": state["risk_policy"],
            "neural_network": state["neural_network"],
        }

    @app.post("/v1/config")
    async def update_config(payload: ConfigUpdateRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        try:
            return runtime_engine.update_config(
                variant=payload.variant,
                learning_rate=payload.learning_rate,
                max_history=payload.max_history,
                auto_persist=payload.auto_persist,
                strategy_selection_mode=payload.strategy_selection_mode,
                max_active_strategies=payload.max_active_strategies,
                hybrid_model_enabled=payload.hybrid_model_enabled,
                neural_network_enabled=payload.neural_network_enabled,
                max_confidence_cap=payload.max_confidence_cap,
                dataset_path=payload.dataset_path,
                dataset_recording=payload.dataset_recording,
                risk_policy=payload.risk_policy,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/calibration/run")
    async def run_calibration(payload: CalibrationRunRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        source_numbers = payload.numbers or list(runtime_engine.history)
        if not source_numbers:
            raise HTTPException(status_code=400, detail="Calibration requires explicit numbers or an active session history.")

        try:
            result = calibrate_strategy_weights(
                source_numbers,
                burn_in=payload.burn_in,
                minimum_confidence=payload.minimum_confidence,
                epochs=payload.epochs,
                initial_weights=runtime_engine.weights,
                validation_mode=payload.validation_mode,
                holdout_ratio=payload.holdout_ratio,
                walk_forward_window=payload.walk_forward_window,
                variant=runtime_engine.variant,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        response: dict[str, object] = {
            **result,
            "applied": False,
            "active_table_id": runtime_engine.table_id,
        }
        if payload.apply:
            applied = runtime_engine.set_strategy_weights(result["suggested_weights"], persist=True)
            response["applied"] = True
            response["applied_weights"] = applied
            response["active_learning"] = runtime_engine.snapshot_state()["learning"]
        response["promotion_entry"] = runtime_engine.record_promotion_result(result, applied=payload.apply, persist=True)
        return response

    @app.post("/v1/benchmark/run")
    async def run_benchmark(payload: BenchmarkRunRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        source_numbers = payload.numbers or list(runtime_engine.history)
        if not source_numbers:
            raise HTTPException(status_code=400, detail="Benchmark requires explicit numbers or an active session history.")
        return run_latency_benchmark(source_numbers, variant=runtime_engine.variant, repeats=payload.repeats)

    @app.post("/v1/simulator/run")
    async def run_simulator(payload: SimulatorRunRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        source_numbers = payload.numbers or list(runtime_engine.history)
        if not source_numbers:
            raise HTTPException(status_code=400, detail="Simulator requires explicit numbers or an active session history.")
        return run_strategy_simulator(
            source_numbers,
            burn_in=payload.burn_in,
            minimum_confidence=payload.minimum_confidence,
            variant=runtime_engine.variant,
            random_trials=payload.random_trials,
        )

    @app.post("/v1/laboratory/run")
    async def run_lab(payload: LabRunRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        source_numbers = payload.numbers or list(runtime_engine.history)
        if not source_numbers:
            raise HTTPException(status_code=400, detail="Laboratory mode requires explicit numbers or an active session history.")
        return run_laboratory(source_numbers, variant=runtime_engine.variant, burn_in=payload.burn_in)

    @app.post("/v1/dataset/split")
    async def split_dataset(payload: DatasetSplitRequest) -> dict[str, object]:
        return split_jsonl_dataset(
            payload.input_path,
            train_path=payload.train_path,
            validation_path=payload.validation_path,
            train_ratio=payload.train_ratio,
        )

    @app.post("/v1/analyze")
    async def analyze(payload: AnalyzeRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        try:
            return runtime_engine.analyze(payload.numbers, minimum_confidence=payload.minimum_confidence).to_dict()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/session/seed")
    async def seed(payload: SeedRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        try:
            runtime_engine.seed(payload.numbers, replace=payload.replace, reset_learning=payload.reset_learning)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return runtime_engine.snapshot_state()

    @app.post("/v1/session/spin")
    async def spin(payload: SpinRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        try:
            accepted = runtime_engine.record_spin(payload.number)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        report = runtime_engine.analyze_current(minimum_confidence=payload.minimum_confidence).to_dict()
        return {
            **accepted,
            "table_id": runtime_engine.table_id,
            "history_size": len(runtime_engine.history),
            "report": report,
        }

    @app.get("/v1/session/state")
    async def session_state(request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        return runtime_engine.snapshot_state()

    @app.post("/v1/session/reset")
    async def reset(payload: ResetRequest, request: Request) -> dict[str, object]:
        runtime_engine: RouletteEngine = request.app.state.engine
        runtime_engine.reset(keep_learning_state=payload.keep_learning_state)
        return runtime_engine.snapshot_state()

    @app.websocket("/ws/live")
    async def live_socket(websocket: WebSocket) -> None:
        await websocket.accept()
        runtime_engine: RouletteEngine = websocket.app.state.engine

        try:
            while True:
                payload = await websocket.receive_json()
                action = str(payload.get("action", "state")).lower()

                if action == "state":
                    await websocket.send_json({"type": "state", "payload": runtime_engine.snapshot_state()})
                    continue

                if action == "seed":
                    runtime_engine.seed(
                        payload.get("numbers", []),
                        replace=bool(payload.get("replace", True)),
                        reset_learning=bool(payload.get("reset_learning", False)),
                    )
                    await websocket.send_json({"type": "seed", "payload": runtime_engine.snapshot_state()})
                    continue

                if action == "analyze":
                    report = runtime_engine.analyze(
                        payload.get("numbers", []),
                        minimum_confidence=float(payload.get("minimum_confidence", 0.55)),
                    ).to_dict()
                    await websocket.send_json({"type": "analyze", "payload": report})
                    continue

                if action == "spin":
                    accepted = runtime_engine.record_spin(payload.get("number"))
                    report = runtime_engine.analyze_current(
                        minimum_confidence=float(payload.get("minimum_confidence", 0.55))
                    ).to_dict()
                    await websocket.send_json(
                        {
                            "type": "spin",
                            "payload": {
                                **accepted,
                                "report": report,
                            },
                        }
                    )
                    continue

                await websocket.send_json({"type": "error", "payload": {"detail": f"Unknown action: {action}"}})
        except (WebSocketDisconnect, ValueError) as exc:
            if isinstance(exc, ValueError):
                await websocket.send_json({"type": "error", "payload": {"detail": str(exc)}})

    return app
