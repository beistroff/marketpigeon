"""The trade journal in a JSON file: no `tables` fixture, so no AWS at all."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from click.testing import CliRunner
from pydantic import ValidationError

from marketpigeon.cli import cli
from marketpigeon.config import get_settings, load
from marketpigeon.portfolio import service
from marketpigeon.store import local
from marketpigeon.store.real import VersionConflict

D = Decimal


def _file():
    return Path(get_settings().journal)


def test_trades_positions_and_cash_live_in_one_file():
    service.set_baseline(D(1000))
    service.record_trade("buy", "BTC", D("0.0001388889"), D("72000.1234567891"), D("0.1"))
    service.record_trade("buy", "SOL", D(4), D(100), note="дешево")
    service.record_trade("sell", "SOL", D(1), D(130), D(2))

    saved = json.loads(_file().read_text(encoding="utf-8"))
    assert saved["about"].startswith("REAL trades")
    assert saved["baseline"]["usdt"] == "1000"
    assert [(t["side"], t["symbol"], t["qty"]) for t in saved["trades"]] == [
        ("BUY", "BTC", "0.0001388889"),
        ("BUY", "SOL", "4"),
        ("SELL", "SOL", "1"),
    ]
    assert saved["trades"][0]["price"] == "72000.1234567891"
    assert saved["trades"][1]["note"] == "дешево"

    state = service.summary()
    sol = next(p for p in state.open_positions if p.symbol == "SOL")
    assert (sol.qty, sol.avg_price, sol.cost_basis, sol.realised_pnl) == (3, 100, 300, 28)
    assert state.cash_usdt == D(1000) - state.invested_usdt + 28


def test_stale_version_writes_nothing():
    service.record_trade("buy", "SOL", D(1), D(100))
    before = _file().read_text(encoding="utf-8")
    position = local.PositionRepo().get("SOL")
    with pytest.raises(VersionConflict):
        local.TradeRepo().add({}, position, expected_version=None)
    assert _file().read_text(encoding="utf-8") == before


def test_broken_file_is_reported_and_left_alone():
    _file().write_text('{"trades": [', encoding="utf-8")
    add = ["trade", "add", "--side", "buy", "--symbol", "SOL", "--qty", "1", "--price", "100"]
    result = CliRunner().invoke(cli, add)
    assert result.exit_code == 1
    assert "is not valid JSON" in json.loads(result.output)["error"]
    assert _file().read_text(encoding="utf-8") == '{"trades": ['


def test_a_mistyped_journal_setting_is_refused():
    with pytest.raises(ValidationError):
        load({"SENTINEL_JOURNAL": "dynamo"})
