# Paper books

A paper book is simulated money for one model. You give it a starting sum, a model trades it on real prices, and code keeps the score. Nothing is bought, and your real trade journal is never touched.

Use it to see whether a model can trade at all before you listen to it, or to compare models: one book each, same rules, same days.

## Contents

- [Try it by hand](#try-it-by-hand)
- [What you can set](#what-you-can-set)
- [What is fixed](#what-is-fixed)
- [Let a model trade it](#let-a-model-trade-it)
- [Read the result](#read-the-result)
- [The file](#the-file)

## Try it by hand

```bash
pigeon paper start --book demo --usdt 1000
pigeon paper buy SOL --book demo --usdt 100 --note "bounce from the 7-day low"
pigeon paper status --book demo --format telegram
pigeon paper sell SOL --book demo --pct 50 --note "target reached"
pigeon paper report --book demo --format telegram
```

`paper buy` needs a CoinMarketCap key, to check that the coin is in the top 50 ([setup](aws.md#keys)). The other commands need nothing.

## What you can set

| Option | Command | Default | What it does |
| --- | --- | --- | --- |
| `--book NAME` | all | required | The book: lowercase letters, digits and `-`, up to 30 characters. One per model, e.g. `deepseek`, `haiku` |
| `--usdt N` | `start` | `2000` | Starting cash (1 or more) |
| `--usdt N` | `buy` | required | Cash to spend, fee included |
| `--pct P` | `sell` | `100` | Share of the position to sell, in % |
| `--note TEXT` | `buy`, `sell` | required | The reason. The report quotes it, and `status` shows the latest buy's note next to the position, so write the plan in it: stop, target, when to leave |
| `--days N` | `report` | `7` | Days back, up to 365 |
| `--format` | all | `json` | `json` for a model, `telegram` for a short text |
| `SENTINEL_PAPER_DIR` | environment | `~/sentinel/paper` | Folder of the book files |

The model, its prompt, how often it runs and how much it may put in one coin are not settings of `pigeon`: you choose them in your scheduler and your prompt.

## What is fixed

So that the model cannot flatter itself:

- **Code sets the price:** the exchange price at that moment (at most 5 minutes old). The model cannot name its own.
- **A fee of 0.1 % on each side.**
- **Spot only**, no shorts and no leverage, and buys only in the top 50 coins by market cap.
- **No more than the cash it has.** A refused trade prints `{"error": "..."}` and changes nothing.
- **A book cannot be restarted.** A new run gets a new name (`deepseek-2`).

Nothing sells on its own: a stop in a note is only a plan until the next run acts on it.

## Let a model trade it

`pigeon` does not call a model itself. You need two things: an agent that can run commands, and a scheduler that starts it, usually once a day.

1. Open the book once: `pigeon paper start --book haiku`.
2. Take the prompts [paper-decision.md](../examples/paper-decision.md) (the daily run) and [paper-weekly.md](../examples/paper-weekly.md) (the weekly report). Change the rules to yours; `{book}` is replaced below.
3. Pick a scheduler.

### Cron and an agent on the command line

Any agent works that takes a prompt, runs shell commands and exits. With Claude Code, put this in `paper-run.sh`:

```bash
#!/bin/sh
# paper-run.sh BOOK PROMPT_FILE
cd "$(dirname "$0")" || exit 1
claude -p "$(sed "s/{book}/$1/g" "$2")" --model "$1" --allowedTools "Bash(pigeon *)"
```

`claude` must be installed and logged in on that machine. `--allowedTools` lets it run `pigeon` without asking. Here the book has the model's name, so one script serves every book. In `crontab -e` (cron uses the machine's time zone and a short `PATH`, so set it):

```cron
PATH=/home/you/.local/bin:/usr/local/bin:/usr/bin:/bin
30 10 * * *  /home/you/paper/paper-run.sh haiku paper-decision.md >> /home/you/paper/haiku.log 2>&1
30 15 * * 1  /home/you/paper/paper-run.sh haiku paper-weekly.md   >> /home/you/paper/haiku.log 2>&1
```

On Windows, Task Scheduler can run the same command daily.

### OpenClaw automations

OpenClaw runs the agent itself and can send the weekly report to a chat:

```bash
openclaw automations add --name "Paper haiku" --cron "30 10 * * *" --tz UTC --session isolated --model <model> --message "$(sed 's/{book}/haiku/g' examples/paper-decision.md)" --timeout-seconds 900 --no-deliver
openclaw automations add --name "Paper weekly haiku" --cron "30 15 * * 1" --tz UTC --session isolated --model <model> --message "$(sed 's/{book}/haiku/g' examples/paper-weekly.md)" --timeout-seconds 600 --announce --channel telegram --to <chat-id>
```

`--model` takes a name from `openclaw models list`. Allow the agent to run `pigeon` without asking.

### Only the value, no model

`pigeon paper status --book haiku` on a schedule saves one value point per run. More points make the worst drop in the report more exact.

## Read the result

`paper report` compares the book with two baselines since its start: keeping the cash, and holding BTC bought at the start (fee paid). A model that beats neither added nothing.

- **Give it time.** One good week proves little; judge after about 8 weeks.
- **Keep the model and the prompt fixed** for the whole run. Change one and open a new book, or you cannot tell what made the difference.
- **Worst drop** is read from the saved value points, so a fall between two runs stays invisible.
- **One writer per book.** Two runs on the same book at the same moment keep only the later one, so start the books some minutes apart.

## The file

Each book is one JSON file, `<SENTINEL_PAPER_DIR>/<book>.json`, with the start, cash, positions, trades and value points. Back it up by copying it; delete a book by deleting it.
