from __future__ import annotations

import math
from collections import Counter
from typing import Callable, Sequence

from .constants import (
    display_number,
    get_layout,
    color_of,
    neighbors_of,
    parse_roulette_number,
    range_of,
    serialize_layout,
)


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(value, upper))


def validate_numbers(numbers: Sequence[int | str], *, variant: str = "european") -> list[int]:
    validated: list[int] = []
    for number in numbers:
        validated.append(parse_roulette_number(number, variant=variant))
    return validated


def _current_streak(history: Sequence[int], classifier: Callable[[int], str | None]) -> dict[str, int | str | None]:
    current_value: str | None = None
    length = 0

    for number in reversed(history):
        value = classifier(number)
        if value is None:
            if current_value is None:
                continue
            break
        if current_value is None:
            current_value = value
            length = 1
            continue
        if value == current_value:
            length += 1
        else:
            break

    return {"value": current_value, "length": length}


def _zero_gap(history: Sequence[int], *, zero_values: set[int]) -> int | None:
    for offset, number in enumerate(reversed(history)):
        if number in zero_values:
            return offset
    return None


def _normalized_entropy(counter: Counter[int], total: int, *, total_slots: int) -> float:
    if total == 0:
        return 0.0
    entropy = 0.0
    for hits in counter.values():
        probability = hits / total
        entropy -= probability * math.log2(probability)
    return round(entropy / math.log2(total_slots), 4)


def _hot_or_cold(counter: Counter[int], reverse: bool, *, total_slots: int, limit: int = 5) -> list[dict[str, int | str]]:
    ordered = sorted(
        ((number, counter.get(number, 0)) for number in range(total_slots)),
        key=lambda item: (-item[1], item[0]) if reverse else (item[1], item[0]),
    )
    return [{"number": number, "display": display_number(number), "hits": hits} for number, hits in ordered[:limit]]


def _distribution(counter: Counter[int], *, total_slots: int) -> list[dict[str, int | str]]:
    return [
        {
            "number": number,
            "display": display_number(number),
            "hits": counter.get(number, 0),
        }
        for number in range(total_slots)
    ]


def build_statistics(numbers: Sequence[int | str], *, variant: str = "european") -> dict[str, object]:
    layout = get_layout(variant)
    history = validate_numbers(numbers, variant=layout.variant)
    counter = Counter(history)
    zero_values = set(layout.zeros)
    non_zero = [number for number in history if number not in zero_values]

    color_streak = _current_streak(history, lambda number: color_of(number, variant=layout.variant) if number not in zero_values else None)
    parity_streak = _current_streak(
        history,
        lambda number: "even" if number not in zero_values and number % 2 == 0 else ("odd" if number not in zero_values else None),
    )
    range_streak = _current_streak(history, lambda number: range_of(number, variant=layout.variant))

    streaks = {
        "color": color_streak,
        "parity": parity_streak,
        "range": range_streak,
    }
    dominant_streak = max(streaks.items(), key=lambda item: item[1]["length"])

    color_balance = {
        "red": sum(1 for number in history if number in layout.red_numbers),
        "black": sum(1 for number in history if number in layout.black_numbers),
        "green": sum(counter.get(number, 0) for number in layout.zeros),
    }

    parity_balance = {
        "even": sum(1 for number in non_zero if number % 2 == 0),
        "odd": sum(1 for number in non_zero if number % 2 == 1),
    }

    high_low_balance = {
        "low": sum(1 for number in history if number in layout.low_range),
        "high": sum(1 for number in history if number in layout.high_range),
    }

    dozen_balance = {
        "first": sum(1 for number in history if number in layout.dozens[0]),
        "second": sum(1 for number in history if number in layout.dozens[1]),
        "third": sum(1 for number in history if number in layout.dozens[2]),
    }

    column_balance = {
        "first": sum(1 for number in history if number in layout.columns[0]),
        "second": sum(1 for number in history if number in layout.columns[1]),
        "third": sum(1 for number in history if number in layout.columns[2]),
    }

    sector_source = non_zero[-30:]
    sector_balance: dict[str, dict[str, float | int]] = {}
    for name, members in layout.sectors.items():
        hits = sum(1 for number in sector_source if number in members)
        observed = hits / len(sector_source) if sector_source else 0.0
        expected = len(members) / layout.total_slots
        sector_balance[name] = {
            "label": layout.sector_labels[name],
            "hits": hits,
            "observed_share": round(observed, 4),
            "expected_share": round(expected, 4),
            "pressure": round(expected - observed, 4),
        }

    last_number = history[-1] if history else None
    last_non_zero = non_zero[-1] if non_zero else None
    fallback_center = layout.zeros[0]
    neighbor_members = (
        neighbors_of(last_non_zero, radius=2, variant=layout.variant)
        if last_non_zero is not None
        else neighbors_of(fallback_center, radius=2, variant=layout.variant)
    )
    neighbor_source = non_zero[-6:]
    neighbor_hits = sum(1 for number in neighbor_source if number in neighbor_members)
    neighbor_density = neighbor_hits / len(neighbor_source) if neighbor_source else 0.0

    return {
        "layout": serialize_layout(layout),
        "last_numbers": history[-12:],
        "last_numbers_display": [display_number(number) for number in history[-12:]],
        "last_number": last_number,
        "last_number_display": display_number(last_number) if last_number is not None else None,
        "last_non_zero": last_non_zero,
        "last_non_zero_display": display_number(last_non_zero) if last_non_zero is not None else None,
        "unique_numbers": len(set(history)),
        "zero_count": sum(counter.get(number, 0) for number in layout.zeros),
        "zero_gap": _zero_gap(history, zero_values=zero_values),
        "entropy": _normalized_entropy(counter, len(history), total_slots=layout.total_slots),
        "color_balance": color_balance,
        "parity_balance": parity_balance,
        "high_low_balance": high_low_balance,
        "dozen_balance": dozen_balance,
        "column_balance": column_balance,
        "hot_numbers": _hot_or_cold(counter, reverse=True, total_slots=layout.total_slots),
        "cold_numbers": _hot_or_cold(counter, reverse=False, total_slots=layout.total_slots),
        "distribution": _distribution(counter, total_slots=layout.total_slots),
        "current_streaks": streaks,
        "dominant_streak": {
            "category": dominant_streak[0],
            "value": dominant_streak[1]["value"],
            "length": dominant_streak[1]["length"],
        },
        "sector_balance": sector_balance,
        "neighbor_band": {
            "members": list(neighbor_members),
            "members_display": [display_number(number) for number in neighbor_members],
            "center": last_non_zero,
            "center_display": display_number(last_non_zero) if last_non_zero is not None else display_number(fallback_center),
            "recent_hits": neighbor_hits,
            "recent_density": round(neighbor_density, 4),
        },
    }
