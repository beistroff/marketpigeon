"""Settings of the CLI.

A few values can be overridden through environment variables (see ``ENV_VARS``). Secrets
never live here; they come from ``marketpigeon.aws``. The ``sentinel`` in the variable,
table and folder names is the project's first name, kept so that existing setups work.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from datetime import date
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
Exchange = Literal["okx", "kraken"]


class MinIntervals(BaseModel):
    """Minimum seconds between two requests to one source, from each free plan's limit.

    Every source that ``marketpigeon.net`` may call needs a field here.
    """

    model_config = ConfigDict(frozen=True)

    cmc: float = 2.0  # CoinMarketCap Basic: 30 requests per minute
    feargreed: float = 1.0  # alternative.me: 60 requests per minute
    newsapi: float = 1.0  # NewsAPI.org developer plan: 100 requests per day
    okx: float = 0.05  # OKX public market data: 40 candle requests per 2 s per IP
    kraken: float = 1.0  # Kraken public API: about 1 request per second
    rss: float = 0.0  # news feeds on different sites, each read once per call
    deepseek: float = 0.0  # no command calls it: for code that imports this package
    yahoo: float = 1.0  # Yahoo Finance's public chart API: unpublished limit, 2 calls a brief


class HttpSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    timeout_s: float = 10.0
    retries: int = 3
    # Wait before retries 1, 2 and 3: 1x, 2x and 4x this, at least the source's interval.
    backoff_s: float = 1.0
    # A longer Retry-After (e.g. a used-up daily quota) returns the response at once.
    retry_after_max_s: float = 30.0
    min_interval_s: MinIntervals = Field(default_factory=MinIntervals)


# Names a coin goes by in headlines besides its ticker and its CMC name (top 100, from
# ``cmc.names``). A ticker alone matches unrelated words ("SOL" in Spanish, "ONE", "LINK"),
# so news queries search for both. The large coins' CMC names are repeated here for when there
# is no CMC key, except names that are ordinary words ("Avalanche", "Stellar", "Render").
COIN_NAMES: dict[str, tuple[str, ...]] = {
    "BTC": ("Bitcoin",),
    "ETH": ("Ethereum", "Ether"),
    "XRP": ("Ripple",),
    "BNB": ("Binance Coin",),
    "SOL": ("Solana",),
    "TRX": ("TRON",),
    "HYPE": ("Hyperliquid",),
    "ZEC": ("Zcash",),
    "DOGE": ("Dogecoin",),
    "XMR": ("Monero",),
    "LINK": ("Chainlink",),
    "ADA": ("Cardano",),
    "BCH": ("Bitcoin Cash",),
    "LTC": ("Litecoin",),
    "NEAR": ("NEAR Protocol",),
    "UNI": ("Uniswap",),
    "SUI": ("Sui",),
    "HBAR": ("Hedera",),
    "TAO": ("Bittensor",),
    "SHIB": ("Shiba Inu",),
    "ENA": ("Ethena",),
    "AAVE": ("Aave",),
    "DOT": ("Polkadot",),
    "ALGO": ("Algorand",),
    "WLD": ("Worldcoin",),
    "ONDO": ("Ondo",),
    "ETC": ("Ethereum Classic",),
    "ARB": ("Arbitrum",),
    "KAS": ("Kaspa",),
    "FIL": ("Filecoin",),
    "APT": ("Aptos",),
    "TIA": ("Celestia",),
}

# Free crypto news feeds (no key, minutes old), by the name shown as a headline's source.
# Valid RSS 2.0 on 2026-10-17 (CryptoSlate on 2026-12-15).
NEWS_FEEDS: dict[str, str] = {
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "The Block": "https://www.theblock.co/rss.xml",
    "Decrypt": "https://decrypt.co/feed",
    "CryptoSlate": "https://cryptoslate.com/feed/",
}

# World and markets news for the daily brief only (a coin's snapshot stays on the crypto
# feeds): stock sell-offs and AI or rate scares reach crypto. Valid RSS on 7 Nov;
# the Fed's own rate decisions and statements on 2026-12-15.
MACRO_FEEDS: dict[str, str] = {
    "CNBC": "https://www.cnbc.com/id/10000664/device/rss/rss.html",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_monetary.xml",
}


# FOMC rate decisions (the second day of each meeting), from the Federal Reserve's
# calendar (federalreserve.gov/monetarypolicy/fomccalendars.htm, checked 2026-10-17).
# Dates are tentative until the meeting before; add the next year when the Fed publishes it.
FOMC_DECISIONS: tuple[date, ...] = (
    date(2026, 10, 28),
    date(2026, 12, 9),
    date(2027, 1, 27),
    date(2027, 3, 17),
    date(2027, 4, 28),
    date(2027, 6, 9),
    date(2027, 7, 28),
    date(2027, 9, 15),
    date(2027, 10, 27),
    date(2027, 12, 8),
)


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    region: str = "us-east-1"
    # The API keys' path in AWS SSM, such as "/my/keys/". Unset: variables such as CMC_API_KEY.
    keys: str | None = None
    real_table: str = "sentinel-real"
    sim_table: str = "sentinel-sim"
    # WARNING keeps CLI calls quiet.
    log_level: LogLevel = "WARNING"
    http: HttpSettings = Field(default_factory=HttpSettings)
    coin_names: dict[str, tuple[str, ...]] = Field(default_factory=lambda: dict(COIN_NAMES))
    news_feeds: dict[str, str] = Field(default_factory=lambda: dict(NEWS_FEEDS))
    # Candle sources in the order tried. Binance answers HTTP 451 from AWS, so it is not one.
    exchanges: tuple[Exchange, ...] = ("okx", "kraken")
    candle_cache_s: float = 300.0
    cache_dir: Path = Path("~/.cache/sentinel").expanduser()
    # Real trades, positions and cash: a .json file here, or "dynamodb" for ``real_table``.
    journal: str = Field(default="~/sentinel/real-portfolio.json", pattern=r"^dynamodb$|\.json$")
    # Paper portfolios, one JSON file per book.
    paper_dir: Path = Path("~/sentinel/paper").expanduser()
    fomc_decisions: tuple[date, ...] = FOMC_DECISIONS

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("keys")
    @classmethod
    def _ssm_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.startswith("/"):
            raise ValueError("set the path of your keys in AWS SSM, such as /my/keys/")
        return value.rstrip("/") + "/"

    @field_validator("cache_dir", "paper_dir")
    @classmethod
    def _home(cls, value: Path) -> Path:
        return value.expanduser()


# Environment variable for each overridable field.
ENV_VARS = {
    "region": "AWS_REGION",
    "keys": "SENTINEL_KEYS",
    "real_table": "SENTINEL_REAL_TABLE",
    "sim_table": "SENTINEL_SIM_TABLE",
    "log_level": "SENTINEL_LOG_LEVEL",
    "cache_dir": "SENTINEL_CACHE_DIR",
    "journal": "SENTINEL_JOURNAL",
    "paper_dir": "SENTINEL_PAPER_DIR",
}


def load(env: Mapping[str, str] | None = None) -> Settings:
    """Defaults plus the overrides set in ``env`` (``os.environ`` when omitted)."""
    env = os.environ if env is None else env
    return Settings(**{field: env[var] for field, var in ENV_VARS.items() if env.get(var)})


@cache
def get_settings() -> Settings:
    """Settings for this process, read from the environment once."""
    return load()
