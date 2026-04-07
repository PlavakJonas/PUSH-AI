from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Iterable, Sequence

from .strategies import BaseStrategy


def _coerce_strategy_items(items: object) -> list[BaseStrategy]:
    if items is None:
        return []
    if isinstance(items, BaseStrategy):
        return [items]
    if isinstance(items, Sequence) and not isinstance(items, (str, bytes)):
        strategies: list[BaseStrategy] = []
        for item in items:
            if isinstance(item, type) and issubclass(item, BaseStrategy):
                strategies.append(item())
            elif isinstance(item, BaseStrategy):
                strategies.append(item)
            else:
                raise ValueError(f"Unsupported plugin strategy object: {item!r}")
        return strategies
    raise ValueError(f"Unsupported plugin return payload: {items!r}")


def load_plugin_strategies(plugin_directories: Iterable[str | Path] | None) -> list[BaseStrategy]:
    if not plugin_directories:
        return []

    discovered: list[BaseStrategy] = []
    for raw_directory in plugin_directories:
        directory = Path(raw_directory)
        if not directory.exists() or not directory.is_dir():
            continue

        for plugin_path in sorted(directory.glob("*.py")):
            spec = importlib.util.spec_from_file_location(f"push_ai_plugin_{plugin_path.stem}", plugin_path)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            if hasattr(module, "register"):
                discovered.extend(_coerce_strategy_items(module.register()))
                continue
            if hasattr(module, "STRATEGIES"):
                discovered.extend(_coerce_strategy_items(getattr(module, "STRATEGIES")))

    return discovered
