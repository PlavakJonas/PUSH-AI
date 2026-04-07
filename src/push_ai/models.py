from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


def _round(value: float) -> float:
    return round(value, 4)


@dataclass(frozen=True)
class BetCandidate:
    key: str
    label: str
    members: tuple[int, ...]
    score: float
    coverage: float
    rationale: str
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "members": list(self.members),
            "score": _round(self.score),
            "coverage": _round(self.coverage),
            "rationale": self.rationale,
            "tags": list(self.tags),
        }


@dataclass(frozen=True)
class StrategyResult:
    strategy: str
    category: str
    window: int
    weight: float
    candidates: tuple[BetCandidate, ...]
    notes: tuple[str, ...] = ()

    def best(self) -> BetCandidate:
        return max(self.candidates, key=lambda item: item.score)

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "category": self.category,
            "window": self.window,
            "weight": _round(self.weight),
            "notes": list(self.notes),
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }


@dataclass(frozen=True)
class Recommendation:
    strategy: str
    category: str
    key: str
    label: str
    confidence: int
    raw_score: float
    weighted_score: float
    coverage: float
    members: tuple[int, ...]
    rationale: str
    weight: float
    tags: tuple[str, ...] = ()
    neural_score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "category": self.category,
            "key": self.key,
            "label": self.label,
            "confidence": self.confidence,
            "raw_score": _round(self.raw_score),
            "weighted_score": _round(self.weighted_score),
            "coverage": _round(self.coverage),
            "members": list(self.members),
            "rationale": self.rationale,
            "weight": _round(self.weight),
            "tags": list(self.tags),
            "neural_score": _round(self.neural_score) if self.neural_score is not None else None,
        }


@dataclass(frozen=True)
class AnalysisReport:
    name: str
    version: str
    variant: str
    history_size: int
    processing_ms: float
    recommendations: tuple[Recommendation, ...]
    strategies: tuple[StrategyResult, ...]
    statistics: dict[str, Any]
    learning_state: dict[str, Any]
    disclaimer: str
    generated_at: str

    @classmethod
    def now(
        cls,
        *,
        name: str,
        version: str,
        variant: str,
        history_size: int,
        processing_ms: float,
        recommendations: tuple[Recommendation, ...],
        strategies: tuple[StrategyResult, ...],
        statistics: dict[str, Any],
        learning_state: dict[str, Any],
        disclaimer: str,
    ) -> "AnalysisReport":
        return cls(
            name=name,
            version=version,
            variant=variant,
            history_size=history_size,
            processing_ms=processing_ms,
            recommendations=recommendations,
            strategies=strategies,
            statistics=statistics,
            learning_state=learning_state,
            disclaimer=disclaimer,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "variant": self.variant,
            "history_size": self.history_size,
            "processing_ms": _round(self.processing_ms),
            "generated_at": self.generated_at,
            "recommendations": [item.to_dict() for item in self.recommendations],
            "strategies": [item.to_dict() for item in self.strategies],
            "statistics": self.statistics,
            "learning_state": self.learning_state,
            "disclaimer": self.disclaimer,
        }
