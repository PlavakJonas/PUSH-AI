from __future__ import annotations

from fastapi.testclient import TestClient

from push_ai import RouletteEngine, TableProfileStore
from push_ai.api import create_app


def make_client(tmp_path) -> TestClient:
    engine = RouletteEngine(store=TableProfileStore(tmp_path), table_id="api-table")
    return TestClient(create_app(engine))


def test_health_endpoint(tmp_path):
    client = make_client(tmp_path)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["name"] == "PUSH AI"
    assert response.json()["table_id"] == "api-table"


def test_analyze_endpoint(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/v1/analyze",
        json={"numbers": [32, 15, 19, 4, 21, 2, 25, 17, 34, 6], "minimum_confidence": 0.0},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["recommendations"]
    assert payload["history_size"] == 10
    assert payload["recommendations"][0]["neural_score"] is not None


def test_session_flow_and_metrics(tmp_path):
    client = make_client(tmp_path)
    seed_response = client.post("/v1/session/seed", json={"numbers": [32, 15, 19, 4, 21], "replace": True})
    assert seed_response.status_code == 200
    assert seed_response.json()["history_size"] == 5

    spin_response = client.post("/v1/session/spin", json={"number": 2, "minimum_confidence": 0.0})
    assert spin_response.status_code == 200
    payload = spin_response.json()
    assert payload["accepted_number"] == 2
    assert payload["report"]["recommendations"]

    metrics_response = client.get("/v1/dashboard/metrics")
    assert metrics_response.status_code == 200
    metrics = metrics_response.json()
    assert metrics["performance"]["analysis_count"] >= 1
    assert metrics["table_id"] == "api-table"


def test_profile_endpoints_and_dashboard(tmp_path):
    client = make_client(tmp_path)

    load_response = client.post("/v1/profiles/load", json={"table_id": "Mesa A", "create": True})
    assert load_response.status_code == 200
    assert load_response.json()["table_id"] == "mesa-a"

    save_response = client.post("/v1/profiles/save", json={"table_id": "Mesa A"})
    assert save_response.status_code == 200

    profiles_response = client.get("/v1/profiles")
    assert profiles_response.status_code == 200
    assert profiles_response.json()["profiles"]

    dashboard_response = client.get("/dashboard")
    assert dashboard_response.status_code == 200
    assert "PUSH AI Dashboard" in dashboard_response.text
    assert "Production readiness" in dashboard_response.text
    assert "Number density" in dashboard_response.text


def test_config_update_endpoint(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/v1/config",
        json={
            "learning_rate": 0.08,
            "max_history": 128,
            "auto_persist": True,
            "strategy_selection_mode": "adaptive",
            "max_active_strategies": 3,
            "hybrid_model_enabled": True,
            "neural_network_enabled": False,
            "max_confidence_cap": 0.9,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["learning_rate"] == 0.08
    assert payload["max_history"] == 128
    assert payload["strategy_selection_mode"] == "adaptive"
    assert payload["hybrid_model_enabled"] is True
    assert payload["neural_network_enabled"] is False


def test_calibration_endpoint_and_apply(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/v1/calibration/run",
        json={
            "numbers": [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24, 16, 33],
            "burn_in": 8,
            "epochs": 2,
            "validation_mode": "auto",
            "walk_forward_window": 4,
            "apply": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["suggested_weights"]
    assert payload["applied"] is True
    assert payload["applied_weights"]
    assert payload["requested_validation_mode"] == "auto"
    assert payload["validation_mode"] in {"holdout", "walk_forward", "replay"}
    assert payload["promotion"]["decision"] in {"promote", "review", "hold"}
    assert payload["promotion_entry"]["decision"] in {"promote", "review", "hold"}

    metrics_response = client.get("/v1/dashboard/metrics")
    assert metrics_response.status_code == 200
    metrics = metrics_response.json()
    assert metrics["promotion"]["latest"]["decision"] == payload["promotion_entry"]["decision"]
    assert metrics["promotion"]["history"]


def test_benchmark_simulator_lab_and_metrics_export_endpoints(tmp_path):
    client = make_client(tmp_path)
    numbers = [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24]

    benchmark_response = client.post("/v1/benchmark/run", json={"numbers": numbers, "repeats": 3})
    assert benchmark_response.status_code == 200
    assert benchmark_response.json()["strategies"]

    simulator_response = client.post("/v1/simulator/run", json={"numbers": numbers, "burn_in": 8, "random_trials": 4})
    assert simulator_response.status_code == 200
    assert simulator_response.json()["top_recommendation"]["rounds"] > 0

    lab_response = client.post("/v1/laboratory/run", json={"numbers": numbers, "burn_in": 8})
    assert lab_response.status_code == 200
    assert lab_response.json()["best"] is not None

    metrics_response = client.get("/v1/metrics/export?format=prometheus")
    assert metrics_response.status_code == 200
    assert "push_ai_analysis_count" in metrics_response.text


def test_websocket_live_flow(tmp_path):
    client = make_client(tmp_path)
    with client.websocket_connect("/ws/live") as websocket:
        websocket.send_json({"action": "seed", "numbers": [32, 15, 19, 4, 21], "replace": True})
        seeded = websocket.receive_json()
        assert seeded["type"] == "seed"
        assert seeded["payload"]["history_size"] == 5

        websocket.send_json({"action": "spin", "number": 2, "minimum_confidence": 0.0})
        spun = websocket.receive_json()
        assert spun["type"] == "spin"
        assert spun["payload"]["report"]["recommendations"]
