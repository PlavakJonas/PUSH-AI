from __future__ import annotations

from dataclasses import dataclass
from typing import Any

EUROPEAN_TOTAL_SLOTS = 37
AMERICAN_TOTAL_SLOTS = 38
DOUBLE_ZERO = 37

RED_NUMBERS = frozenset((1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36))
BLACK_NUMBERS = frozenset((2, 4, 6, 8, 10, 11, 13, 15, 17, 20, 22, 24, 26, 28, 29, 31, 33, 35))

EUROPEAN_WHEEL_ORDER = (
    0,
    32,
    15,
    19,
    4,
    21,
    2,
    25,
    17,
    34,
    6,
    27,
    13,
    36,
    11,
    30,
    8,
    23,
    10,
    5,
    24,
    16,
    33,
    1,
    20,
    14,
    31,
    9,
    22,
    18,
    29,
    7,
    28,
    12,
    35,
    3,
    26,
)

AMERICAN_WHEEL_ORDER = (
    0,
    28,
    9,
    26,
    30,
    11,
    7,
    20,
    32,
    17,
    5,
    22,
    34,
    15,
    3,
    24,
    36,
    13,
    1,
    DOUBLE_ZERO,
    27,
    10,
    25,
    29,
    12,
    8,
    19,
    31,
    18,
    6,
    21,
    33,
    16,
    4,
    23,
    35,
    14,
    2,
)

DOZEN_1 = tuple(range(1, 13))
DOZEN_2 = tuple(range(13, 25))
DOZEN_3 = tuple(range(25, 37))
DOZENS = (DOZEN_1, DOZEN_2, DOZEN_3)

COLUMN_1 = tuple(number for number in range(1, 37) if number % 3 == 1)
COLUMN_2 = tuple(number for number in range(1, 37) if number % 3 == 2)
COLUMN_3 = tuple(number for number in range(1, 37) if number % 3 == 0)
COLUMNS = (COLUMN_1, COLUMN_2, COLUMN_3)

LOW_RANGE = tuple(range(1, 19))
HIGH_RANGE = tuple(range(19, 37))

EUROPEAN_SECTORS = {
    "voisins_du_zero": (22, 18, 29, 7, 28, 12, 35, 3, 26, 0, 32, 15, 19, 4, 21, 2, 25),
    "tiers_du_cylindre": (33, 16, 24, 5, 10, 23, 8, 30, 11, 36, 13, 27),
    "orphelins": (17, 34, 6, 1, 20, 14, 31, 9),
}

AMERICAN_SECTORS = {
    "zero_arc": (28, 9, 26, 30, 11, 7, 20, 32, 17, 5, 22, 34, 15, 3, 24, 36, 13, 0),
    "double_zero_arc": (DOUBLE_ZERO, 27, 10, 25, 29, 12, 8, 19, 31, 18, 6, 21),
    "outer_arc": (33, 16, 4, 23, 35, 14, 2, 1),
}

EUROPEAN_SECTOR_LABELS = {
    "voisins_du_zero": "Voisins du Zero",
    "tiers_du_cylindre": "Tiers du Cylindre",
    "orphelins": "Orphelins",
}

AMERICAN_SECTOR_LABELS = {
    "zero_arc": "Zero Arc",
    "double_zero_arc": "Double Zero Arc",
    "outer_arc": "Outer Arc",
}

ZERO_ALIASES = {
    0: "0",
    DOUBLE_ZERO: "00",
}


@dataclass(frozen=True)
class RouletteLayout:
    variant: str
    total_slots: int
    wheel_order: tuple[int, ...]
    red_numbers: frozenset[int]
    black_numbers: frozenset[int]
    dozens: tuple[tuple[int, ...], ...]
    columns: tuple[tuple[int, ...], ...]
    low_range: tuple[int, ...]
    high_range: tuple[int, ...]
    sectors: dict[str, tuple[int, ...]]
    sector_labels: dict[str, str]
    zeros: tuple[int, ...]
    max_number: int

    @property
    def all_numbers(self) -> tuple[int, ...]:
        return tuple(range(self.max_number + 1))

    @property
    def straight_numbers(self) -> tuple[int, ...]:
        return tuple(number for number in self.all_numbers if number not in self.zeros)


EUROPEAN_LAYOUT = RouletteLayout(
    variant="european",
    total_slots=EUROPEAN_TOTAL_SLOTS,
    wheel_order=EUROPEAN_WHEEL_ORDER,
    red_numbers=RED_NUMBERS,
    black_numbers=BLACK_NUMBERS,
    dozens=DOZENS,
    columns=COLUMNS,
    low_range=LOW_RANGE,
    high_range=HIGH_RANGE,
    sectors=EUROPEAN_SECTORS,
    sector_labels=EUROPEAN_SECTOR_LABELS,
    zeros=(0,),
    max_number=36,
)

AMERICAN_LAYOUT = RouletteLayout(
    variant="american",
    total_slots=AMERICAN_TOTAL_SLOTS,
    wheel_order=AMERICAN_WHEEL_ORDER,
    red_numbers=RED_NUMBERS,
    black_numbers=BLACK_NUMBERS,
    dozens=DOZENS,
    columns=COLUMNS,
    low_range=LOW_RANGE,
    high_range=HIGH_RANGE,
    sectors=AMERICAN_SECTORS,
    sector_labels=AMERICAN_SECTOR_LABELS,
    zeros=(0, DOUBLE_ZERO),
    max_number=DOUBLE_ZERO,
)

TOTAL_SLOTS = EUROPEAN_LAYOUT.total_slots
WHEEL_ORDER = EUROPEAN_LAYOUT.wheel_order
SECTORS = EUROPEAN_LAYOUT.sectors
SECTOR_LABELS = EUROPEAN_LAYOUT.sector_labels


def normalize_variant(variant: str) -> str:
    normalized = variant.strip().lower()
    if normalized not in {"european", "american"}:
        raise ValueError(f"Unsupported roulette variant: {variant!r}")
    return normalized


def get_layout(variant: str = "european") -> RouletteLayout:
    normalized = normalize_variant(variant)
    if normalized == "american":
        return AMERICAN_LAYOUT
    return EUROPEAN_LAYOUT


def display_number(number: int) -> str:
    return ZERO_ALIASES.get(number, str(number))


def parse_roulette_number(value: int | str, *, variant: str = "european") -> int:
    layout = get_layout(variant)
    if isinstance(value, bool):
        raise ValueError("Boolean values are not valid roulette numbers.")

    if isinstance(value, str):
        raw = value.strip()
        if raw == "":
            raise ValueError("Empty roulette values are not valid.")
        if raw == "00":
            if layout.variant != "american":
                raise ValueError("00 is only valid for the american roulette variant.")
            return DOUBLE_ZERO
        try:
            number = int(raw)
        except ValueError as exc:
            raise ValueError(f"Invalid roulette value: {value!r}") from exc
    elif isinstance(value, int):
        number = value
    else:
        raise ValueError(f"Invalid roulette value: {value!r}")

    if not 0 <= number <= layout.max_number:
        raise ValueError(
            f"Roulette values for {layout.variant} must stay between 0 and {layout.max_number}. Received: {value}"
        )
    if number == DOUBLE_ZERO and layout.variant != "american":
        raise ValueError("37 / 00 is only valid for the american roulette variant.")
    return number


def color_of(number: int, *, variant: str = "european") -> str:
    layout = get_layout(variant)
    if number in layout.zeros:
        return "green"
    if number in layout.red_numbers:
        return "red"
    return "black"


def dozen_of(number: int) -> str | None:
    if 1 <= number <= 12:
        return "first"
    if 13 <= number <= 24:
        return "second"
    if 25 <= number <= 36:
        return "third"
    return None


def column_of(number: int, *, variant: str = "european") -> str | None:
    layout = get_layout(variant)
    if number in layout.zeros:
        return None
    remainder = number % 3
    if remainder == 1:
        return "first"
    if remainder == 2:
        return "second"
    return "third"


def range_of(number: int, *, variant: str = "european") -> str | None:
    if 1 <= number <= 18:
        return "low"
    if 19 <= number <= 36:
        return "high"
    return None


def neighbors_of(number: int, radius: int = 2, *, variant: str = "european") -> tuple[int, ...]:
    layout = get_layout(variant)
    if number not in layout.wheel_order:
        return ()

    index = layout.wheel_order.index(number)
    members = {number}
    for offset in range(1, radius + 1):
        members.add(layout.wheel_order[(index - offset) % len(layout.wheel_order)])
        members.add(layout.wheel_order[(index + offset) % len(layout.wheel_order)])
    return tuple(sorted(members))


def circular_distance(left: int, right: int, *, variant: str = "european") -> int:
    layout = get_layout(variant)
    direct = abs(left - right)
    return min(direct, len(layout.wheel_order) - direct)


def serialize_layout(layout: RouletteLayout) -> dict[str, Any]:
    return {
        "variant": layout.variant,
        "total_slots": layout.total_slots,
        "zeros": [display_number(number) for number in layout.zeros],
        "max_number": layout.max_number,
    }
