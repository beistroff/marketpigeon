"""Headlines from free crypto news feeds (RSS, no key).

These are minutes old. Feeds are read in parallel and merged: newest first, each link
once, the last 24 h only. A feed that fails is skipped and named in ``Feeds.failed``;
only when every feed fails is it an error.
"""

from __future__ import annotations

import io
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import feedparser

from marketpigeon import net
from marketpigeon.config import get_settings
from marketpigeon.data import SourceError, cmc

RENAMED = re.compile(r"^(.+?) \(prev\. (.+)\)$")
WINDOW = timedelta(hours=24)
# Feeds are optional extras: give up sooner than the 10 s default so one slow feed does
# not hold up the whole snapshot.
TIMEOUT_S = 5

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Headline:
    title: str
    source: str
    url: str


@dataclass(frozen=True)
class Item:
    headline: Headline
    published: datetime


@dataclass(frozen=True)
class Feeds:
    items: list[Item]  # newest first
    failed: list[str]

    def market(self, btc: int, others: int, skip: frozenset[str] = frozenset()) -> list[Headline]:
        """BTC's newest headlines, then the newest others, whatever they name (a scare that
        moves the whole market often names no coin), leaving out the links in ``skip`` (as
        ``plain_link`` gives them)."""
        left = [i.headline for i in self.items if plain_link(i.headline.url) not in skip]
        first = [h for h in self.coin("BTC", len(self.items)) if h in left][:btc]
        return first + [h for h in left if h not in first][:others]

    def coin(self, symbol: str, limit: int = 5) -> list[Headline]:
        """The newest headlines that name the coin (its ticker in capitals, or its name)."""
        ticker = symbol.upper()
        names = coin_names(ticker)
        found = [i.headline for i in self.items if names_coin(i.headline.title, ticker, names)]
        return found[:limit]


def recent(now: datetime | None = None, feeds: dict[str, str] | None = None) -> Feeds:
    """The items of ``feeds`` (default: the configured crypto feeds) from the 24 h before
    ``now``."""
    now = now or datetime.now(UTC)
    feeds = get_settings().news_feeds if feeds is None else feeds
    if not feeds:
        return Feeds([], [])
    with ThreadPoolExecutor(max_workers=len(feeds)) as pool:
        futures = {name: pool.submit(_read, name, url) for name, url in feeds.items()}
    items, failed = [], []
    for name, future in futures.items():
        try:
            items += future.result()
        except SourceError as exc:
            log.warning("feed unavailable", extra={"source": name, "error": type(exc).__name__})
            failed.append(name)
    if feeds and len(failed) == len(feeds):
        raise SourceError("RSS: every feed failed")
    seen, merged = set(), []
    for item in sorted(items, key=lambda i: i.published, reverse=True):
        link = plain_link(item.headline.url)
        if now - WINDOW <= item.published <= now and link not in seen:
            seen.add(link)
            merged.append(item)
    return Feeds(merged, failed)


def _read(name: str, url: str) -> list[Item]:
    response = net.session("rss").get(url, timeout=TIMEOUT_S)
    if response.status_code != 200:
        raise SourceError(f"RSS {name}: HTTP {response.status_code}")
    # As a stream: given plain bytes, feedparser would open a file if the reply were a path.
    parsed = feedparser.parse(io.BytesIO(response.content))
    # No version: no RSS or Atom found (e.g. a maintenance page).
    if not parsed.get("version"):  # an empty body has no such key
        raise SourceError(f"RSS {name}: not a feed")
    items = []
    for entry in parsed.entries:
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        title, link = (entry.get("title") or "").strip(), entry.get("link") or ""
        # Without a date there is no telling whether it is from the last 24 h.
        if stamp and title and link:
            published = datetime(*stamp[:6], tzinfo=UTC)
            items.append(Item(Headline(title=title, source=name, url=link), published))
    return items


def coin_names(ticker: str) -> tuple[str, ...]:
    """The coin's CMC name plus its extra aliases in config (``Ether``, ``Ripple``). A
    renamed coin's CMC name ("Gram (prev. Toncoin)") gives both names."""
    name = cmc.names().get(ticker)
    renamed = RENAMED.match(name) if name else None
    found = (
        *(renamed.groups() if renamed else (name,)),
        *get_settings().coin_names.get(ticker, ()),
    )
    return tuple(dict.fromkeys(n for n in found if n and n != ticker))


def names_coin(title: str, ticker: str, names: tuple[str, ...]) -> bool:
    """Does the title name the coin? The ticker and the names count only as written ("SOL",
    "Sky"), so a plain word ("sky-high") is not a coin."""
    if re.search(rf"\b{re.escape(ticker)}\b", title):
        return True
    return any(re.search(rf"\b{re.escape(name)}\b", title) for name in names)


def plain_link(url: str) -> str:
    """The link without query, fragment or trailing slash (feeds add tracking tags)."""
    parts = urlsplit(url)
    return f"{parts.netloc.lower()}{parts.path.rstrip('/')}"
