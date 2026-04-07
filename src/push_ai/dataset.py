from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .constants import display_number


class JsonlDatasetRecorder:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, payload: Mapping[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def split_jsonl_dataset(
    input_path: str | Path,
    *,
    train_path: str | Path,
    validation_path: str | Path,
    train_ratio: float = 0.8,
) -> dict[str, Any]:
    source = Path(input_path)
    train_target = Path(train_path)
    validation_target = Path(validation_path)
    train_target.parent.mkdir(parents=True, exist_ok=True)
    validation_target.parent.mkdir(parents=True, exist_ok=True)

    lines = [line for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    split_index = max(1, int(round(len(lines) * train_ratio))) if lines else 0
    train_lines = lines[:split_index]
    validation_lines = lines[split_index:]

    train_target.write_text("\n".join(train_lines) + ("\n" if train_lines else ""), encoding="utf-8")
    validation_target.write_text("\n".join(validation_lines) + ("\n" if validation_lines else ""), encoding="utf-8")

    return {
        "input_path": str(source),
        "train_path": str(train_target),
        "validation_path": str(validation_target),
        "total_records": len(lines),
        "train_records": len(train_lines),
        "validation_records": len(validation_lines),
        "train_ratio": round(train_ratio, 4),
    }


def build_dataset_entry(
    *,
    table_id: str,
    variant: str,
    history: Sequence[int],
    recommendations: Sequence[Mapping[str, Any]],
    actual_number: int,
    recorded_at: str,
    risk_advice: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "table_id": table_id,
        "variant": variant,
        "recorded_at": recorded_at,
        "history_size": len(history),
        "history": list(history),
        "history_display": [display_number(number) for number in history],
        "actual_number": actual_number,
        "actual_number_display": display_number(actual_number),
        "recommendations": list(recommendations),
        "risk_advice": dict(risk_advice or {}),
    }
