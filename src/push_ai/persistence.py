from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any


def _promotion_semaphore(decision: str) -> str:
    normalized = str(decision or "").strip().lower()
    if normalized == "promote":
        return "green"
    if normalized == "review":
        return "yellow"
    return "red"


def _latest_promotion_payload(payload: dict[str, Any]) -> dict[str, Any]:
    promotion_history = payload.get("promotion_history", [])
    if not promotion_history:
        return {
            "promotion_decision": None,
            "promotion_score": None,
            "promotion_recorded_at": None,
            "promotion_semaphore": None,
            "promotion_applied": False,
        }

    latest = promotion_history[-1]
    decision = latest.get("decision")
    return {
        "promotion_decision": decision,
        "promotion_score": latest.get("score"),
        "promotion_recorded_at": latest.get("recorded_at"),
        "promotion_semaphore": latest.get("semaphore", _promotion_semaphore(str(decision or ""))),
        "promotion_applied": bool(latest.get("applied", False)),
    }


class BaseTableProfileStore:
    backend_name = "base"

    def normalize_table_id(self, table_id: str) -> str:
        normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", table_id.strip()).strip("-._").lower()
        if not normalized:
            raise ValueError("table_id must contain at least one valid character.")
        return normalized

    def location_for(self, table_id: str) -> str:
        raise NotImplementedError

    def load(self, table_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def save(self, table_id: str, payload: dict[str, Any]) -> str:
        raise NotImplementedError

    def list_profiles(self) -> list[dict[str, Any]]:
        raise NotImplementedError


class JsonTableProfileStore(BaseTableProfileStore):
    """Stores one JSON profile per roulette table/profile."""

    backend_name = "json"

    def __init__(self, root_dir: str | Path | None = None) -> None:
        base_dir = Path(root_dir) if root_dir is not None else Path.cwd() / ".push_ai"
        self.root_dir = base_dir
        self.tables_dir = self.root_dir / "tables"
        self.tables_dir.mkdir(parents=True, exist_ok=True)

    def profile_path(self, table_id: str) -> Path:
        normalized = self.normalize_table_id(table_id)
        return self.tables_dir / f"{normalized}.json"

    def location_for(self, table_id: str) -> str:
        return str(self.profile_path(table_id))

    def load(self, table_id: str) -> dict[str, Any] | None:
        path = self.profile_path(table_id)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def save(self, table_id: str, payload: dict[str, Any]) -> str:
        path = self.profile_path(table_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        temp_path.replace(path)
        return str(path)

    def list_profiles(self) -> list[dict[str, Any]]:
        profiles: list[dict[str, Any]] = []
        for path in sorted(self.tables_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue

            profiles.append(
                {
                    "table_id": payload.get("table_id", path.stem),
                    "history_size": len(payload.get("history", [])),
                    "updated_at": payload.get("updated_at"),
                    "created_at": payload.get("created_at"),
                    "analysis_count": payload.get("runtime_metrics", {}).get("analysis_count", 0),
                    "storage_backend": self.backend_name,
                    "location": str(path),
                    "path": str(path),
                    **_latest_promotion_payload(payload),
                }
            )

        profiles.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return profiles


class SQLiteTableProfileStore(BaseTableProfileStore):
    """Stores roulette table profiles in a single SQLite database."""

    backend_name = "sqlite"

    def __init__(self, database_path: str | Path | None = None) -> None:
        default_path = Path.cwd() / ".push_ai" / "profiles.db"
        raw_path = Path(database_path) if database_path is not None else default_path
        if raw_path.suffix.lower() != ".db":
            raw_path = raw_path / "profiles.db"

        self.database_path = raw_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS table_profiles (
                    table_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    created_at TEXT,
                    updated_at TEXT,
                    history_size INTEGER DEFAULT 0,
                    analysis_count INTEGER DEFAULT 0
                )
                """
            )

    def location_for(self, table_id: str) -> str:
        normalized = self.normalize_table_id(table_id)
        return f"{self.database_path}#{normalized}"

    def load(self, table_id: str) -> dict[str, Any] | None:
        normalized = self.normalize_table_id(table_id)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM table_profiles WHERE table_id = ?",
                (normalized,),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row["payload_json"])

    def save(self, table_id: str, payload: dict[str, Any]) -> str:
        normalized = self.normalize_table_id(table_id)
        payload_json = json.dumps(payload, ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO table_profiles (
                    table_id,
                    payload_json,
                    created_at,
                    updated_at,
                    history_size,
                    analysis_count
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(table_id) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    history_size = excluded.history_size,
                    analysis_count = excluded.analysis_count
                """,
                (
                    normalized,
                    payload_json,
                    payload.get("created_at"),
                    payload.get("updated_at"),
                    len(payload.get("history", [])),
                    payload.get("runtime_metrics", {}).get("analysis_count", 0),
                ),
            )
        return self.location_for(normalized)

    def list_profiles(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT table_id, created_at, updated_at, history_size, analysis_count
                , payload_json
                FROM table_profiles
                ORDER BY COALESCE(updated_at, '') DESC
                """
            ).fetchall()

        profiles = []
        for row in rows:
            try:
                payload = json.loads(row["payload_json"])
            except json.JSONDecodeError:
                payload = {}

            profiles.append(
                {
                    "table_id": row["table_id"],
                    "history_size": row["history_size"],
                    "updated_at": row["updated_at"],
                    "created_at": row["created_at"],
                    "analysis_count": row["analysis_count"],
                    "storage_backend": self.backend_name,
                    "location": self.location_for(row["table_id"]),
                    "path": self.location_for(row["table_id"]),
                    **_latest_promotion_payload(payload),
                }
            )
        return profiles


def create_profile_store(
    backend: str = "json",
    *,
    path: str | Path | None = None,
) -> BaseTableProfileStore:
    normalized = backend.strip().lower()
    if normalized == "json":
        return JsonTableProfileStore(path)
    if normalized == "sqlite":
        return SQLiteTableProfileStore(path)
    raise ValueError(f"Unsupported profile store backend: {backend!r}")


TableProfileStore = JsonTableProfileStore
