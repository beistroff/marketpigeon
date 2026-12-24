import json

import pytest
from click.testing import CliRunner

from marketpigeon.cli import cli
from marketpigeon.data import cmc, feargreed, news_rss

# The `apis` fixture (conftest.py) serves the recorded fixtures from local servers.
QUOTES = "/v1/cryptocurrency/quotes/latest"
GLOBAL = "/v1/global-metrics/quotes/latest"
CMC_INVALID_KEY = (401, {}, {"status": {"error_code": 1001, "error_message": "API key invalid"}})


def _run(*args):
    return CliRunner().invoke(cli, list(args))


def _json(result):
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


# --- clients ---------------------------------------------------------------------------


def test_listings_parse_and_send_the_key_in_a_header(apis):
    coins = cmc.listings(5)
    assert [c.symbol for c in coins] == ["BTC", "ETH", "USDT", "SOL", "XRP"]
    assert coins[0].vol_mc == pytest.approx(30e9 / 1.6e12)
    request = apis.cmc.seen[0]
    assert request.headers["X-CMC_PRO_API_KEY"] == apis.keys.cmc
    assert apis.keys.cmc not in request.path


def test_global_metrics_tolerate_missing_fields(apis):
    # Field names are not confirmed by CMC's docs yet (test_live_cmc checks them).
    apis.cmc.routes[GLOBAL] = (200, {}, {"status": {"error_code": 0}, "data": {}})
    assert cmc.global_metrics() == cmc.Market(None, None, None)


def test_renamed_coin_keeps_both_names(apis, monkeypatch):
    monkeypatch.setattr(cmc, "names", lambda: {"GRAM": "Gram (prev. Toncoin)"})
    assert news_rss.coin_names("GRAM") == ("Gram", "Toncoin")


def test_a_plain_word_is_not_a_coin_name():
    assert news_rss.names_coin("Sky upgrade ships", "SKY", ("Sky",))
    assert not news_rss.names_coin("Stocks hit sky-high levels", "SKY", ("Sky",))


def test_coin_names_without_cmc_fall_back_to_config(apis):
    apis.cmc.routes["/v1/cryptocurrency/listings/latest"] = (500, {})
    assert (news_rss.coin_names("SOL"), news_rss.coin_names("BTC")) == ((), ("Bitcoin",))


# --- commands --------------------------------------------------------------------------


def test_overview_json(apis):
    result = _run("market", "overview", "--symbol", "BTC,SOL")
    data = _json(result)
    assert data["market"] == {
        "fear_greed": 41,
        "btc_dominance": 58.1,
        "total_mcap_chg_24h": 1.23,
        "stablecoin_share": 7.9,
    }
    assert [c["symbol"] for c in data["coins"]] == ["BTC", "SOL"]
    assert "missing" not in data
    assert len(result.stdout) < 500  # lands in the agent's context


def test_overview_telegram(apis):
    result = _run("market", "overview", "--symbol", "BTC,SOL", "--format", "telegram")
    lines = result.stdout.strip().splitlines()
    assert lines == [
        "Market: F&G 41, BTC dom 58.1%, mcap +1.2% 24h, stables 7.9%",
        "BTC $81,250 (+1.2% 24h)",
        "SOL $72.60 (-1.5% 24h)",
    ]


def test_overview_survives_a_missing_source(apis):
    apis.fng.routes["/fng/"] = (200, {}, b"<html>maintenance</html>")  # not JSON
    data = _json(_run("market", "overview", "--symbol", "BTC,NOPE"))
    assert data["market"]["fear_greed"] is None
    assert data["missing"] == ["feargreed"]
    assert data["unknown_symbols"] == ["NOPE"]


def test_weekly_candles_cover_two_years(trending):
    text = _run("market", "candles", "SOL", "--format", "telegram").stdout
    assert text.splitlines() == [
        "SOL weekly, 104 candles from 26 Oct 2024",
        "Close $90.22 then, now $100.00 (+10.8%)",
        "High $101.00 (17 Oct 2026), low $89.32 (26 Oct 2024)",
    ]
    data = _json(_run("market", "candles", "SOL"))
    assert (len(data["candles"]), data["last_open"], data["high"]["price"]) == (104, True, 101.0)


def test_source_error_is_one_json_line_and_exit_1(apis):
    apis.cmc.routes[QUOTES] = CMC_INVALID_KEY
    result = _run("market", "overview", "--symbol", "BTC")
    assert result.exit_code == 1
    error = json.loads(result.stdout)["error"]
    assert error == f"CMC {QUOTES}: HTTP 401, error 1001"


# JSON and telegram share the same error and log paths.
@pytest.mark.parametrize("failing", [False, True])
def test_keys_never_leak(apis, monkeypatch, failing):
    monkeypatch.setenv("SENTINEL_LOG_LEVEL", "DEBUG")
    if failing:
        for path in (QUOTES, GLOBAL):
            apis.cmc.routes[path] = CMC_INVALID_KEY
    result = _run("market", "overview", "--symbol", "BTC,SOL")
    assert result.stdout.strip()
    assert apis.keys.cmc not in result.stdout + result.stderr


# --- live smoke tests (opt-in: pytest -m live, under aws-vault, SENTINEL_KEYS set) -----


@pytest.mark.live
def test_live_cmc():
    assert len(cmc.listings(3)) == 3
    assert "BTC" in cmc.quotes(["BTC"])
    market = cmc.global_metrics()  # confirms the global-metrics field names
    assert market.btc_dominance and market.stablecoin_share
    assert market.total_mcap_chg_24h is not None


@pytest.mark.live
def test_live_fear_and_greed():
    assert 0 <= feargreed.latest().value <= 100
