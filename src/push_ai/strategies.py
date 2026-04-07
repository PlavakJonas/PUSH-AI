from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from .analytics import clamp
from .constants import (
    display_number,
    get_layout,
    circular_distance,
    neighbors_of,
)
from .models import BetCandidate, StrategyResult


def _layout(statistics: dict[str, object]):
    variant = statistics.get("layout", {}).get("variant", "european")
    return get_layout(variant)


def _coverage(members: Sequence[int], *, total_slots: int) -> float:
    return len(set(members)) / total_slots


class BaseStrategy(ABC):
    name = "base"
    category = "generic"
    window = 12

    @abstractmethod
    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        raise NotImplementedError


class ColorBalanceStrategy(BaseStrategy):
    name = "color_balance"
    category = "color"
    window = 18

    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        layout = _layout(statistics)
        recent = [number for number in history[-self.window :] if number not in set(layout.zeros)]
        if len(recent) < 4:
            candidate = BetCandidate(
                key="red",
                label="Red",
                members=tuple(sorted(layout.red_numbers)),
                score=0.51,
                coverage=_coverage(layout.red_numbers, total_slots=layout.total_slots),
                rationale="Waiting for more colored spins before increasing signal strength.",
                tags=("warmup", "mean-reversion"),
            )
            return StrategyResult(self.name, self.category, self.window, weight, (candidate,))

        red_count = sum(1 for number in recent if number in layout.red_numbers)
        black_count = len(recent) - red_count
        imbalance = abs(red_count - black_count) / len(recent)
        streak = statistics["current_streaks"]["color"]

        if streak["length"] >= 3 and streak["value"] in {"red", "black"}:
            target = "black" if streak["value"] == "red" else "red"
            score = clamp(0.53 + streak["length"] * 0.03 + imbalance * 0.15, 0.53, 0.82)
            rationale = f"Recent color streak reached {streak['length']} spins, so PUSH AI leans into reversion."
            tags = ("streak-reversion", "fast-signal")
        else:
            target = "black" if red_count > black_count else "red"
            score = clamp(0.51 + imbalance * 0.42, 0.51, 0.8)
            rationale = f"Recent color balance is {red_count} red vs {black_count} black, favoring the lagging side."
            tags = ("balance", "recent-window")

        members = tuple(sorted(layout.black_numbers if target == "black" else layout.red_numbers))
        candidate = BetCandidate(
            key=target,
            label=target.capitalize(),
            members=members,
            score=score,
            coverage=_coverage(members, total_slots=layout.total_slots),
            rationale=rationale,
            tags=tags,
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


class ParityBalanceStrategy(BaseStrategy):
    name = "parity_balance"
    category = "parity"
    window = 18

    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        layout = _layout(statistics)
        recent = [number for number in history[-self.window :] if number not in set(layout.zeros)]
        if len(recent) < 4:
            candidate = BetCandidate(
                key="even",
                label="Even",
                members=tuple(number for number in layout.straight_numbers if number % 2 == 0),
                score=0.51,
                coverage=len(tuple(number for number in layout.straight_numbers if number % 2 == 0)) / layout.total_slots,
                rationale="Waiting for more non-zero spins before amplifying parity bias.",
                tags=("warmup", "mean-reversion"),
            )
            return StrategyResult(self.name, self.category, self.window, weight, (candidate,))

        even_count = sum(1 for number in recent if number % 2 == 0)
        odd_count = len(recent) - even_count
        imbalance = abs(even_count - odd_count) / len(recent)
        streak = statistics["current_streaks"]["parity"]

        if streak["length"] >= 3 and streak["value"] in {"even", "odd"}:
            target = "odd" if streak["value"] == "even" else "even"
            score = clamp(0.53 + streak["length"] * 0.03 + imbalance * 0.14, 0.53, 0.81)
            rationale = f"Parity streak reached {streak['length']} spins, which makes the opposite side the faster contrarian play."
            tags = ("streak-reversion", "parity")
        else:
            target = "odd" if even_count > odd_count else "even"
            score = clamp(0.51 + imbalance * 0.4, 0.51, 0.79)
            rationale = f"Recent parity balance is {even_count} even vs {odd_count} odd, pushing toward the cooler side."
            tags = ("balance", "parity")

        members = tuple(number for number in layout.straight_numbers if (number % 2 == 0) == (target == "even"))
        candidate = BetCandidate(
            key=target,
            label=target.capitalize(),
            members=members,
            score=score,
            coverage=_coverage(members, total_slots=layout.total_slots),
            rationale=rationale,
            tags=tags,
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


class HighLowBalanceStrategy(BaseStrategy):
    name = "high_low_balance"
    category = "high_low"
    window = 18

    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        layout = _layout(statistics)
        recent = [number for number in history[-self.window :] if number not in set(layout.zeros)]
        if len(recent) < 4:
            candidate = BetCandidate(
                key="low",
                label="Low (1-18)",
                members=layout.low_range,
                score=0.51,
                coverage=len(layout.low_range) / layout.total_slots,
                rationale="Waiting for more spins before weighting low/high imbalance.",
                tags=("warmup",),
            )
            return StrategyResult(self.name, self.category, self.window, weight, (candidate,))

        low_count = sum(1 for number in recent if 1 <= number <= 18)
        high_count = len(recent) - low_count
        imbalance = abs(low_count - high_count) / len(recent)
        streak = statistics["current_streaks"]["range"]

        if streak["length"] >= 3 and streak["value"] in {"low", "high"}:
            target = "high" if streak["value"] == "low" else "low"
            score = clamp(0.53 + streak["length"] * 0.03 + imbalance * 0.14, 0.53, 0.81)
            rationale = f"Range streak reached {streak['length']} spins, so the opposite half becomes the quick reset candidate."
            tags = ("streak-reversion", "range")
        else:
            target = "high" if low_count > high_count else "low"
            score = clamp(0.51 + imbalance * 0.4, 0.51, 0.79)
            rationale = f"Recent range balance is {low_count} low vs {high_count} high, favoring the cooler half."
            tags = ("balance", "range")

        members = layout.low_range if target == "low" else layout.high_range
        candidate = BetCandidate(
            key=target,
            label="Low (1-18)" if target == "low" else "High (19-36)",
            members=members,
            score=score,
            coverage=_coverage(members, total_slots=layout.total_slots),
            rationale=rationale,
            tags=tags,
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


class DoubleDozenStrategy(BaseStrategy):
    name = "double_dozen_cover"
    category = "dozens"
    window = 24

    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        layout = _layout(statistics)
        recent = [number for number in history[-self.window :] if number not in set(layout.zeros)]
        if len(recent) < 6:
            members = tuple(sorted(layout.dozens[0] + layout.dozens[1]))
            candidate = BetCandidate(
                key="dozen_1_2",
                label="1st + 2nd dozen",
                members=members,
                score=0.57,
                coverage=_coverage(members, total_slots=layout.total_slots),
                rationale="Warmup mode uses broad cover while PUSH AI builds a larger recent window.",
                tags=("double-cover", "warmup"),
            )
            return StrategyResult(self.name, self.category, self.window, weight, (candidate,))

        counts = [sum(1 for number in recent if number in dozen) for dozen in layout.dozens]
        chosen = tuple(sorted(sorted(range(3), key=lambda index: counts[index])[:2]))
        members = tuple(sorted(layout.dozens[chosen[0]] + layout.dozens[chosen[1]]))
        gap = (max(counts) - min(counts)) / len(recent)

        labels = {
            (0, 1): "1st + 2nd dozen",
            (0, 2): "1st + 3rd dozen",
            (1, 2): "2nd + 3rd dozen",
        }
        candidate = BetCandidate(
            key=f"dozen_{chosen[0] + 1}_{chosen[1] + 1}",
            label=labels[chosen],
            members=members,
            score=clamp(0.57 + gap * 0.34, 0.57, 0.84),
            coverage=_coverage(members, total_slots=layout.total_slots),
            rationale=f"Recent dozen counts are {counts[0]} / {counts[1]} / {counts[2]}, so PUSH AI covers the two lighter lanes.",
            tags=("double-cover", "dozens", "mean-reversion"),
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


class DoubleColumnStrategy(BaseStrategy):
    name = "double_column_cover"
    category = "columns"
    window = 24

    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        layout = _layout(statistics)
        recent = [number for number in history[-self.window :] if number not in set(layout.zeros)]
        if len(recent) < 6:
            members = tuple(sorted(layout.columns[0] + layout.columns[1]))
            candidate = BetCandidate(
                key="column_1_2",
                label="1st + 2nd column",
                members=members,
                score=0.57,
                coverage=_coverage(members, total_slots=layout.total_slots),
                rationale="Warmup mode uses broad cover while PUSH AI collects more column data.",
                tags=("double-cover", "warmup"),
            )
            return StrategyResult(self.name, self.category, self.window, weight, (candidate,))

        counts = [sum(1 for number in recent if number in column) for column in layout.columns]
        chosen = tuple(sorted(sorted(range(3), key=lambda index: counts[index])[:2]))
        members = tuple(sorted(layout.columns[chosen[0]] + layout.columns[chosen[1]]))
        gap = (max(counts) - min(counts)) / len(recent)

        labels = {
            (0, 1): "1st + 2nd column",
            (0, 2): "1st + 3rd column",
            (1, 2): "2nd + 3rd column",
        }
        candidate = BetCandidate(
            key=f"column_{chosen[0] + 1}_{chosen[1] + 1}",
            label=labels[chosen],
            members=members,
            score=clamp(0.57 + gap * 0.34, 0.57, 0.84),
            coverage=_coverage(members, total_slots=layout.total_slots),
            rationale=f"Recent column counts are {counts[0]} / {counts[1]} / {counts[2]}, so PUSH AI covers the two lighter columns.",
            tags=("double-cover", "columns", "mean-reversion"),
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


class SectorPressureStrategy(BaseStrategy):
    name = "sector_pressure"
    category = "sector"
    window = 30

    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        layout = _layout(statistics)
        recent = [number for number in history[-self.window :] if number not in set(layout.zeros)]
        default_sector_name = next(iter(layout.sectors))
        if len(recent) < 8:
            members = tuple(layout.sectors[default_sector_name])
            candidate = BetCandidate(
                key=default_sector_name,
                label=layout.sector_labels[default_sector_name],
                members=members,
                score=0.42,
                coverage=_coverage(members, total_slots=layout.total_slots),
                rationale="Sector mode is in neutral warmup, defaulting to the broadest physical slice.",
                tags=("sector", "warmup"),
            )
            return StrategyResult(self.name, self.category, self.window, weight, (candidate,))

        best_name = default_sector_name
        best_pressure = float("-inf")
        best_hits = 0
        best_observed = 0.0
        best_expected = 0.0

        for name, members in layout.sectors.items():
            hits = sum(1 for number in recent if number in members)
            observed = hits / len(recent)
            expected = len(members) / layout.total_slots
            pressure = expected - observed
            if pressure > best_pressure:
                best_name = name
                best_pressure = pressure
                best_hits = hits
                best_observed = observed
                best_expected = expected

        members = tuple(layout.sectors[best_name])
        candidate = BetCandidate(
            key=best_name,
            label=layout.sector_labels[best_name],
            members=members,
            score=clamp(0.4 + max(best_pressure, 0.0) * 1.35, 0.4, 0.76),
            coverage=_coverage(members, total_slots=layout.total_slots),
            rationale=(
                f"{layout.sector_labels[best_name]} hit {best_hits} times in the recent sector window, "
                f"with observed share {best_observed:.1%} vs expected {best_expected:.1%}."
            ),
            tags=("sector", "wheel-layout", "pressure"),
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


class NeighborClusterStrategy(BaseStrategy):
    name = "neighbor_cluster"
    category = "neighbors"
    window = 8

    def analyze(self, history: Sequence[int], statistics: dict[str, object], weight: float) -> StrategyResult:
        layout = _layout(statistics)
        zero_values = set(layout.zeros)
        recent = [number for number in history[-self.window :] if number not in zero_values]
        center = recent[-1] if recent else layout.zeros[0]
        members = neighbors_of(center, radius=2, variant=layout.variant)
        recent_focus = recent[-6:]
        recent_hits = sum(1 for number in recent_focus if number in members)
        density = recent_hits / len(recent_focus) if recent_focus else 0.0

        compactness = 0.0
        if len(recent_focus) >= 2:
            positions = [layout.wheel_order.index(number) for number in recent_focus]
            distances = [
                circular_distance(positions[index], positions[index - 1], variant=layout.variant)
                for index in range(1, len(positions))
            ]
            average_distance = sum(distances) / len(distances)
            compactness = clamp((8.0 - average_distance) / 8.0, 0.0, 1.0)

        score = clamp(0.33 + density * 0.34 + compactness * 0.18, 0.33, 0.74)
        rationale = (
            f"Neighbor band around {center} captured {recent_hits}/{len(recent_focus) or 1} recent non-zero hits "
            f"and keeps wheel travel compact."
        )
        if not recent_focus:
            rationale = "No non-zero history yet, so PUSH AI keeps a neutral 5-number wheel band."

        candidate = BetCandidate(
            key=f"neighbors_{center}",
            label=f"Neighbors around {display_number(center)}",
            members=members,
            score=score,
            coverage=_coverage(members, total_slots=layout.total_slots),
            rationale=rationale,
            tags=("neighbors", "wheel", "cluster"),
        )
        return StrategyResult(self.name, self.category, self.window, weight, (candidate,))


def default_strategies() -> list[BaseStrategy]:
    return [
        ColorBalanceStrategy(),
        ParityBalanceStrategy(),
        HighLowBalanceStrategy(),
        DoubleDozenStrategy(),
        DoubleColumnStrategy(),
        SectorPressureStrategy(),
        NeighborClusterStrategy(),
    ]
