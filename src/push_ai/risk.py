from __future__ import annotations

from typing import Any, Mapping, Sequence

from .analytics import clamp

DEFAULT_RISK_POLICY = {
    "enabled": True,
    "bankroll": 1000.0,
    "base_unit": 10.0,
    "max_bet_fraction": 0.03,
    "confidence_cap": 0.92,
    "min_confidence_to_bet": 0.55,
    "stop_loss": -250.0,
    "stop_win": 300.0,
    "max_active_recommendations": 1,
}


def normalize_risk_policy(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    source = {**DEFAULT_RISK_POLICY, **dict(payload or {})}
    source["enabled"] = bool(source["enabled"])
    source["bankroll"] = max(float(source["bankroll"]), 0.0)
    source["base_unit"] = max(float(source["base_unit"]), 0.0)
    source["max_bet_fraction"] = clamp(float(source["max_bet_fraction"]), 0.001, 1.0)
    source["confidence_cap"] = clamp(float(source["confidence_cap"]), 0.5, 0.99)
    source["min_confidence_to_bet"] = clamp(float(source["min_confidence_to_bet"]), 0.0, 0.99)
    source["stop_loss"] = float(source["stop_loss"])
    source["stop_win"] = float(source["stop_win"])
    source["max_active_recommendations"] = max(int(source["max_active_recommendations"]), 1)
    return source


def build_risk_advice(
    recommendations: Sequence[Mapping[str, Any]],
    *,
    policy: Mapping[str, Any] | None = None,
    cumulative_result: float = 0.0,
) -> dict[str, Any]:
    normalized = normalize_risk_policy(policy)
    if not normalized["enabled"]:
        return {
            "enabled": False,
            "allowed": False,
            "reason": "Risk policy is disabled.",
            "policy": normalized,
        }

    if cumulative_result <= normalized["stop_loss"]:
        return {
            "enabled": True,
            "allowed": False,
            "reason": "Stop-loss threshold reached.",
            "policy": normalized,
        }

    if cumulative_result >= normalized["stop_win"]:
        return {
            "enabled": True,
            "allowed": False,
            "reason": "Stop-win threshold reached.",
            "policy": normalized,
        }

    top = recommendations[0] if recommendations else None
    if top is None:
        return {
            "enabled": True,
            "allowed": False,
            "reason": "No recommendations available.",
            "policy": normalized,
        }

    capped_confidence = min(float(top["weighted_score"]), normalized["confidence_cap"])
    if capped_confidence < normalized["min_confidence_to_bet"]:
        return {
            "enabled": True,
            "allowed": False,
            "reason": "Top confidence stayed below the minimum threshold.",
            "policy": normalized,
            "top_confidence": round(float(top["weighted_score"]), 4),
            "capped_confidence": round(capped_confidence, 4),
        }

    bankroll = normalized["bankroll"]
    max_fraction_stake = bankroll * normalized["max_bet_fraction"]
    confidence_boost = clamp((capped_confidence - normalized["min_confidence_to_bet"]) / 0.35, 0.0, 1.0)
    suggested_stake = min(max_fraction_stake, normalized["base_unit"] * (1.0 + confidence_boost * 1.5))

    return {
        "enabled": True,
        "allowed": True,
        "reason": "Risk policy allows a controlled bet size.",
        "policy": normalized,
        "top_strategy": top["strategy"],
        "top_label": top["label"],
        "top_confidence": round(float(top["weighted_score"]), 4),
        "capped_confidence": round(capped_confidence, 4),
        "coverage": round(float(top["coverage"]), 4),
        "suggested_stake": round(suggested_stake, 4),
        "max_fraction_stake": round(max_fraction_stake, 4),
        "max_active_recommendations": normalized["max_active_recommendations"],
    }
