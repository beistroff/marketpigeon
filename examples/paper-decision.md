Paper decision for the book `{book}`. A paper book is simulated money: it tests whether you can grow it on your own, judged after at least 8 weeks against keeping the cash and against holding BTC, after fees. Every trade goes through `pigeon paper`; never use `pigeon trade` or `pigeon portfolio` in this run. Run one command per call.

1. `pigeon paper status --book {book}`: cash, positions and value against holding BTC. Run it first every time: it also saves today's value point for the weekly report.
2. Read the market, BTC first: `pigeon market scan`, then `pigeon snapshot SYM` for each coin you hold or consider (at most 4 snapshots).
3. Decide for each position: keep, sell part, or sell all; then whether to buy. Doing nothing is a normal result. Put at most 10 % of the book into one buy. The next check is tomorrow's run, so a position you keep must be fine for a day on its own.
4. Trade with a one-line reason that holds the plan (stop, target, when to leave); the next run and the weekly report read it:
   - `pigeon paper buy SYM --book {book} --usdt N --note "reason"`
   - `pigeon paper sell SYM --book {book} --pct P --note "reason"` (`--pct 100` sells all)

   Code sets the price and the 0.1 % fee. A refused trade (too little cash, not in the top 50) stays refused for this run.
5. Reply in at most 3 lines: each trade with its reason, or `No trade: <reason>`.
