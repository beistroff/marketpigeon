"""Prediction commands: test calls, their grades and their export."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict
from decimal import Decimal
from typing import Any

from marketpigeon.portfolio import service
from marketpigeon.predict.scorer import MIN_GAIN_PCT, ScoreResult
from marketpigeon.store.sim import Prediction
from marketpigeon.views.common import View, _lines, _num


def _prediction(pred: Prediction) -> dict[str, Any]:
    data = asdict(pred)
    data["id"] = data.pop("pred_id")
    decimals = ("confidence", "entry", "target", "stop", "max_adverse_pct", "cost_usd", "nb_p_up")
    for name in decimals:
        data[name] = None if data[name] is None else _num(data[name])
    data["snapshot"] = _floats(pred.snapshot)
    data["checks"] = {name: _floats(check) for name, check in pred.checks.items()}
    return data


def _floats(values: dict[str, Any]) -> dict[str, Any]:
    return {name: _num(v) if isinstance(v, Decimal) else v for name, v in values.items()}


def _levels_line(pred: Prediction) -> str:
    line = f"entry {service.plain(pred.entry)}"
    if pred.target is not None:
        line += f", target {service.plain(pred.target)}"
    if pred.stop is not None:
        line += f", stop {service.plain(pred.stop)}"
    return line


def prediction_logged(pred: Prediction) -> View:
    line = f"Logged {pred.symbol} {pred.action} {pred.horizon_h}h ({pred.pred_id}): "
    line += _levels_line(pred) + "."
    if pred.validator_errors:
        line += f" Invalid: {'; '.join(pred.validator_errors)}."
    if pred.warnings:
        line += f" Warning: {'; '.join(pred.warnings)}."
    return View(_prediction(pred), line)


def prediction(pred: Prediction) -> View:
    """A logged call in full (the "details")."""
    lines = [
        f"{pred.symbol} {pred.action} ({pred.direction}) {pred.horizon_h}h, "
        f"confidence {service.plain(pred.confidence)}, by {pred.model} at {pred.created_at}",
        _levels_line(pred).capitalize(),
        f"BTC: {pred.btc_context}",
        "Reasons: " + ("; ".join(pred.reasons) or "none"),
    ]
    if pred.validator_errors:
        lines.append(f"Invalid: {'; '.join(pred.validator_errors)}")
    elif pred.risk_note:
        lines.append(f"Risk: {pred.risk_note}")
    return View(_prediction(pred), _lines(lines))


def prediction_scored(result: ScoreResult) -> View:
    """One line for the scheduler's run history."""
    data = {
        "checked": result.checked,
        "graded": [p.pred_id for p in result.graded],
        "done": result.done,
        "missing": result.missing,
    }
    line = f"Due {result.checked}: {len(result.graded)} graded, {result.done} done"
    if result.missing:
        line += f"; no candles: {', '.join(result.missing)}"
    return View(data, line)


EXPORT_COLUMNS = [
    "at",
    "id",
    "sym",
    "model",
    "action",
    "h",
    "conf",
    "entry",
    "target",
    "stop",
    "valid",
    "ret",
    "hit",
    "first",
    "adverse",
    "btc",
    "reasons",
]


def predictions_exported(preds: list[Prediction], days: int) -> View:
    """Every call with its result at its own horizon, plus hit rates computed here, so a
    review never has to count."""
    rows, graded, returns = [], [], []
    for p in preds:
        check = p.checks.get(f"h{p.horizon_h}")
        if check:
            graded.append((p, check["hit"]))
            returns.append(check["return_pct"])
        rows.append(
            [
                p.created_at[:16],
                p.pred_id,
                p.symbol,
                _who(p),
                p.action,
                p.horizon_h,
                _num(p.confidence),
                _num(p.entry),
                None if p.target is None else _num(p.target),
                None if p.stop is None else _num(p.stop),
                p.valid,
                _num(check["return_pct"]) if check else None,
                check["hit"] if check else None,
                p.target_hit_first,
                None if p.max_adverse_pct is None else _num(p.max_adverse_pct),
                p.snapshot.get("btc_regime"),
                "; ".join(p.reasons),
            ]
        )
    by_horizon = _hit_rates((f"{p.horizon_h}h", hit) for p, hit in graded)
    by_model = _hit_rates((_who(p), hit) for p, hit in graded)
    # BUY and SELL are right on direction, HOLD when waiting was right: kept apart. Waiting
    # is right on most quiet or falling days, so a HOLD rate means something only above
    # what always waiting would have scored on the same calls.
    by_call = _hit_rates((p.action, hit) for p, hit in graded)
    wait_baseline = (
        round(sum(r <= MIN_GAIN_PCT for r in returns) / len(returns) * 100) if returns else None
    )
    summary = {
        "calls": len(preds),
        "graded": len(graded),
        "open": len(preds) - len(graded),
        "invalid": sum(not p.valid for p in preds),
        "by_horizon": by_horizon,
        "by_model": by_model,
        "by_call": by_call,
        "wait_baseline_pct": wait_baseline,
    }
    data = {"days": days, "summary": summary, "columns": EXPORT_COLUMNS, "rows": rows}
    lines = [
        f"Calls {days}d: {len(preds)}, graded {len(graded)}, open {summary['open']}, "
        f"invalid {summary['invalid']}",
        "By horizon: " + _rates_text(by_horizon),
        "By model: " + _rates_text(by_model),
        "By call: "
        + _rates_text(by_call)
        + (f"; always waiting: {wait_baseline}%" if wait_baseline is not None else ""),
    ]
    return View(data, _lines(lines))


def _who(pred: Prediction) -> str:
    """The chat model, or the arm and its model (two arms can share a model)."""
    return pred.model if pred.arm == "chat" else f"{pred.arm} {pred.model}"


def _hit_rates(pairs: Iterable[tuple[str, bool]]) -> dict[str, dict[str, int]]:
    rates: dict[str, dict[str, int]] = {}
    for name, hit in pairs:
        rate = rates.setdefault(name, {"n": 0, "hits": 0})
        rate["n"] += 1
        rate["hits"] += hit
    for rate in rates.values():
        rate["hit_pct"] = round(rate["hits"] / rate["n"] * 100)
    return rates


def _rates_text(rates: dict[str, dict[str, int]]) -> str:
    return (
        ", ".join(f"{name} {r['hits']}/{r['n']} ({r['hit_pct']}%)" for name, r in rates.items())
        or "none graded"
    )
