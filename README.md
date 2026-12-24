# marketpigeon

A command-line tool that gives an AI agent (or you) ready-made crypto market facts: prices, trend, news, levels, price alerts, a trade journal, paper trading and a journal of predictions that code grades later.

It never trades and never holds exchange keys. It reads public market data, does the arithmetic, and prints the result. It is not financial advice.

```bash
pigeon snapshot SOL --format telegram
```

```text
SOL $89.56 (-1.2% 24h, -6.3% 7d), RSI 41.2
BTC $75,765 neutral: +0.4% 24h, below SMA50, above SMA200; F&G 25
7d range: wicks $86.90 (05 Nov) to $97.40 (02 Nov); closes $88.10 to $95.75
4h setup: trigger close above $91.20; stop $87.50 (-2.3%, 1.1 ATR)
funding +0.0041%/8h, OI +3.2% 7d, L/S 2.1; FOMC 09 Dec (in 30 d)
```

(Example numbers.)

## Contents

- [How it thinks](#how-it-thinks)
- [Install](#install)
- [What it needs](#what-it-needs)
- [Commands](#commands)
- [Run it on a schedule](#run-it-on-a-schedule)
- [Output and errors](#output-and-errors)
- [Development](#development)

## How it thinks

- **Code computes, the model judges.** Fetching, indicators and levels are done in code, so every number is exact and repeatable. A language model only reads the result.
- **BTC first.** Every coin view starts with BTC's regime (`risk_on`, `neutral`, `risk_off`), then the market, then the coin. An altcoin rarely beats a falling BTC.
- **Two outputs for every command.** Compact JSON by default (for an agent to reason on), or `--format telegram`: a few short lines, ready to send to a person.
- **A failed source is named, not fatal.** If one data source is down or has no key, a snapshot still answers and lists that source under `missing`.
- **Free data.** Candles from OKX and Kraken (no key), news from RSS feeds (no key), CoinMarketCap and NewsAPI, both optional, on their free plans.
- **Predictions are graded by code.** A logged call is checked against real candles at its horizon. The model that made a call never grades it.

## Install

Python 3.12 or newer. With [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/):

```bash
uv tool install git+https://github.com/beistroff/marketpigeon
```

```bash
pipx install git+https://github.com/beistroff/marketpigeon
```

Add `@v1.2.3` (a release tag) to pin a version. The command is `pigeon`; `sentinel`, its first name, works too.

These need no account and no key:

```bash
pigeon snapshot ETH --format telegram
pigeon market candles BTC --tf 1d --limit 30 --format telegram
pigeon news alert --format telegram
```

Every group and command explains itself: `pigeon -h`, `pigeon watch add -h`.

## What it needs

| You want | You need |
| --- | --- |
| A coin snapshot, candles, news alerts | Nothing (public APIs) |
| Market-wide commands (`market overview`, `scan`, `brief`), the market block of a snapshot, `paper buy` | A free CoinMarketCap key |
| Most-read news (`news long`, `news world`, `coin_news` in a snapshot) | A free NewsAPI key |
| Paper books | Nothing to store them (local JSON files); the CoinMarketCap key to buy |
| The trade journal (`trade`, `portfolio`) | Nothing: one JSON file on your computer. Or the DynamoDB table `sentinel-real` |
| Watches and predictions (`watch`, `predict`) | The DynamoDB table `sentinel-sim` |

Without a key, the commands that need one say so and the rest work.

### Optional sources

Both are off until you set their key, as an environment variable:

| Source | Variable | Worth it? |
| --- | --- | --- |
| [CoinMarketCap](https://coinmarketcap.com/api/) | `CMC_API_KEY` | Recommended: the market-wide commands need it |
| [NewsAPI](https://newsapi.org/) | `NEWSAPI_KEY` | If you want the most-read stories of the last days. The free plan is about a day late; the RSS headlines, always on, are minutes old |

- **Windows:** Start menu, "Edit environment variables for your account", New.
- **macOS, Linux:** add `export CMC_API_KEY="..."` to `~/.zshrc` or `~/.bashrc`.

Open a new terminal and test it with `pigeon market scan --limit 5` or `pigeon news world`. Set the key yourself, and never paste it into an AI chat. It is plain text on your computer, so the programs you run, an AI agent included, can read it: use a free key made only for this.

### AWS (optional)

`pigeon` does not touch AWS until you ask for it. Set `SENTINEL_KEYS` to your own path in AWS SSM Parameter Store, such as `/my/keys/`, to read the keys from there instead of the variables above; `watch`, `predict` and `health` use DynamoDB when you run them. [docs/aws.md](docs/aws.md) sets both up in a few commands.

`pigeon health` checks what you set up, the CoinMarketCap key and the AWS tables, and exits 1 if something is not ready. What you don't use shows as "not set up" and is no error.

### Settings

Set an environment variable to override a default. `pigeon config show` prints what is in effect.

| Variable | Default | What it is |
| --- | --- | --- |
| `SENTINEL_KEYS` | not set: `CMC_API_KEY` and `NEWSAPI_KEY` | AWS SSM path that holds the keys, such as `/my/keys/` |
| `AWS_REGION` | `us-east-1` | Region of the tables and keys |
| `SENTINEL_JOURNAL` | `~/sentinel/real-portfolio.json` | Your real trades, positions and starting cash: a `.json` file, or `dynamodb` |
| `SENTINEL_REAL_TABLE` | `sentinel-real` | The journal's table when `SENTINEL_JOURNAL` is `dynamodb` |
| `SENTINEL_SIM_TABLE` | `sentinel-sim` | Watches and predictions |
| `SENTINEL_PAPER_DIR` | `~/sentinel/paper` | Paper books, one JSON file each |
| `SENTINEL_CACHE_DIR` | `~/.cache/sentinel` | Candle cache (5 minutes) and small state files |
| `SENTINEL_LOG_LEVEL` | `WARNING` | `DEBUG`, `INFO`, `WARNING` or `ERROR` (logs go to stderr) |

## Commands

Symbols are tickers (`SOL`, not `Solana`). Every command but `config show` takes `--format json|telegram` (default `json`).

### Market

| Command | What it gives |
| --- | --- |
| `snapshot SYMBOL` | One coin in reading order: BTC regime, market, next FOMC, news, flow (funding, open interest, long/short), technicals, 7-day and 30-day levels, strength against BTC. The main command |
| `market scan [--limit 50] [--symbol DOT,ADA]` | One row of signals per top coin; `--symbol` adds coins outside the top N |
| `market brief [--limit 30]` | The facts for a daily note: BTC, top movers, headlines, stock indexes, BTC's levels |
| `market overview [--symbol BTC,SOL]` | Fear & Greed, BTC dominance, market cap, quotes |
| `market candles SYMBOL [--tf 1w\|1d\|4h\|1h\|15m] [--limit 104]` | UTC candles with the range's high and low (default: 104 weeks) |

### News

| Command | What it gives |
| --- | --- |
| `news long SYMBOL [--limit 3]` | The coin's most read headlines of 14 days (NewsAPI key) |
| `news world [--limit 5]` | Most read world news of 3 days that moves markets (NewsAPI key) |
| `news alert` | Major headlines from the crypto feeds, each one once; prints `NO_REPLY` when there are none |

### Watches

A watch is a price level you want to hear about. It sets no money aside.

| Command | What it does |
| --- | --- |
| `watch add SYMBOL --trigger touch_below\|touch_above\|close_below\|close_above --level PRICE [--tf 1d\|4h\|1h] [--target PRICE] [--stop PRICE] [--note TEXT] [--until TIME]` | Adds a watch. `--trigger` and `--level` are required; `--tf` is the candle for close triggers (default `1d`); at `--until` (UTC, like `2030-01-31T16:00Z`) a watch that did not hit closes with one line naming the price |
| `watch list`, `watch remove ID` | Shows or stops active watches |
| `watch check` | Checks every watch once and prints one line per hit or ended watch, or `NO_REPLY`. A hit is reported once. For a scheduler, every 15 minutes |

### Trade journal

Your real trades, typed in after you made them (simulated money is in [paper books](#paper-books)). Amounts are exact decimals. They are saved in `~/sentinel/real-portfolio.json`: back it up, and keep it out of public repos.

| Command | What it does |
| --- | --- |
| `trade add --side buy\|sell --symbol SOL --qty N --price P [--fee F] [--venue TEXT] [--note TEXT]` | Journals a trade and updates the position |
| `portfolio summary` | Cash, open positions, what is deployed and realised |
| `portfolio baseline --usdt N [--replace]` | Sets the starting cash the balance is counted from |

### Paper books

Give a model simulated money and see how it trades, against keeping the cash and against holding BTC. The guide, with every setting and how to schedule it: [docs/paper.md](docs/paper.md).

| Command | What it does |
| --- | --- |
| `paper start --book NAME [--usdt 2000]` | Opens a book; the BTC price now is the hold-BTC baseline |
| `paper buy SYMBOL --book NAME --usdt N --note TEXT` | Buys a top 50 coin with N of the book's cash, fee included |
| `paper sell SYMBOL --book NAME [--pct 100] --note TEXT` | Sells part or all of a position |
| `paper status --book NAME` | Value, cash and positions against holding BTC; saves a value point |
| `paper report --book NAME [--days 7]` | Change, both baselines, worst drop, trades with their reasons |

### Predictions

A prediction is a test call: nothing is bought. Code grades it later.

| Command | What it does |
| --- | --- |
| `predict log --symbol XRP --model NAME --json '{...}'` | Checks a call and stores it with the market it was made in |
| `predict show ID` | One logged call in full |
| `predict score` | Grades every call that is due. For a scheduler, hourly |
| `predict export [--days 14]` | The calls of the last days with results and hit rates, next to what "always wait" would have scored |

The JSON of a call:

```json
{"btc_context": "BTC neutral, below SMA50", "action": "BUY", "direction": "UP",
 "confidence": 0.6, "horizon_h": 24, "entry": 1.183, "target": 1.21, "stop": 1.15,
 "reasons": ["funding neutral", "RSI 54"], "risk_note": "FOMC in 3 days"}
```

`action` is `BUY`, `SELL` or `HOLD`; `horizon_h` is 1, 4, 12, 24, 72 or 168. A BUY needs `target > entry > stop`, a SELL the reverse, a HOLD neither. A call that breaks these, or whose `entry` is more than 1 % from the live price, is still stored but marked invalid. A HOLD means "do not buy now" and is right when the price is not more than 1 % above the entry at the horizon.

## Run it on a schedule

`pigeon` has no background process: any scheduler can run it (cron, systemd timers, Windows Task Scheduler, OpenClaw automations). These three call no model:

| Command | How often | What it prints |
| --- | --- | --- |
| `pigeon watch check --format telegram` | every 15 minutes | One line per hit, or `NO_REPLY` |
| `pigeon news alert --format telegram` | every 30 minutes | Major headlines, or `NO_REPLY` |
| `pigeon predict score` | every hour | What was graded (for the log) |

`NO_REPLY` means "nothing to report". OpenClaw stays silent on it by itself; in your own script, skip it:

```bash
#!/bin/sh
# pigeon-watch.sh, in crontab: */15 * * * * /path/to/pigeon-watch.sh
out=$(pigeon watch check --format telegram 2>/dev/null)
[ "$out" = "NO_REPLY" ] || notify-send "$out"   # or your mail or chat command
```

Cron has a short `PATH`: use the full path that `command -v pigeon` prints.

Paper books need a model to decide; [docs/paper.md](docs/paper.md#let-a-model-trade-it) shows that setup.

## Output and errors

- **stdout** holds the result only: one line of JSON, or the short text.
- **stderr** holds logs, one JSON object per line.
- **A failure** prints `{"error": "..."}` and exits 1. The message holds a status or error code, never a key.
- **A missing source** in a snapshot does not fail the command: look for `missing` in the JSON.

## Development

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -c constraints.txt -e ".[dev]"
pytest            # no network
ruff check . && ruff format --check .
```

`constraints.txt` pins the versions tested together. After upgrading packages and running the tests, re-pin them with `pip freeze --exclude-editable > constraints.txt`.

| Folder in `marketpigeon/` | What is in it |
| --- | --- |
| `cli.py` | The commands: options in, one view out |
| `views/` | Each command's result in both output forms, one module per command group |
| `data/` | One client per source (CoinMarketCap, exchanges, news, Fear & Greed, stock indexes) |
| `signals/` | Indicators, the snapshot and the market scan |
| `alerts/` | Watches and news alerts |
| `portfolio/`, `store/` | The trade journal, the paper books and the DynamoDB tables |
| `predict/` | Logging, validating and grading calls |
