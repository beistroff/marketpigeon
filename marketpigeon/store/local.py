"""The real journal as one JSON file on this computer: trades, positions, starting cash.

The same three classes as ``store.real`` (DynamoDB); the ``journal`` setting picks one.
Numbers are saved as text, so every decimal stays exact.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from marketpigeon.config import get_settings
from marketpigeon.store.real import Baseline, Position, VersionConflict

ABOUT = "REAL trades, positions and cash (paper books are separate files)"
TRADE_FIELDS = ("created_at", "symbol", "side", "qty", "price", "fee", "venue", "note")
POSITION_NUMBERS = ("qty", "avg_price", "cost_basis", "realised_pnl")


class JournalFileError(RuntimeError):
    """The journal file cannot be read. It is left as it is."""


def _path() -> Path:
    return Path(get_settings().journal).expanduser()


def _load() -> dict[str, Any]:
    path = _path()
    if not path.exists():
        return {"about": ABOUT, "baseline": None, "positions": {}, "trades": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise JournalFileError(f"{path} is not valid JSON: {exc}") from exc


# shortcut: no lock, so of two trades saved at the same moment only the later one stays;
# one person types trades in. Add a lock file if a journal gets more writers.
def _save(state: dict[str, Any]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    text = json.dumps(state, indent=1, ensure_ascii=False, default=_text)
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)  # atomic, so a crash never leaves half a journal


def _text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _position(saved: dict[str, Any]) -> Position:
    return Position(**saved | {name: Decimal(saved[name]) for name in POSITION_NUMBERS})


class PositionRepo:
    def get(self, symbol: str) -> Position | None:
        saved = _load()["positions"].get(symbol)
        return _position(saved) if saved else None

    def list(self) -> list[Position]:
        """Every position ever held, closed ones (qty 0) included."""
        return [_position(saved) for saved in _load()["positions"].values()]


class TradeRepo:
    def add(self, trade: dict[str, Any], position: Position, expected_version: int | None) -> None:
        """Write the trade and the new position together, unless the position changed."""
        state = _load()
        saved = state["positions"].get(position.symbol)
        if (saved["version"] if saved else None) != expected_version:
            raise VersionConflict(f"{position.symbol} changed, run the trade again")
        state["trades"].append({name: trade[name] for name in TRADE_FIELDS if name in trade})
        state["positions"][position.symbol] = asdict(position)
        _save(state)


class BaselineRepo:
    def get(self) -> Baseline | None:
        saved = _load()["baseline"]
        return Baseline(Decimal(saved["usdt"]), saved["since"]) if saved else None

    def set(self, usdt: Decimal, since: str) -> Baseline:
        baseline = Baseline(usdt, since)
        _save(_load() | {"baseline": asdict(baseline)})
        return baseline
