Weekly report for the paper book `{book}` (simulated money). Run one command per call.

1. `pigeon paper report --book {book} --days 7 --format telegram`: the report's numbers. Print its lines first, exactly as they are.
2. `pigeon paper report --book {book} --days 7`: the same week as JSON, with every trade and its reason.
3. Under the numbers, 2 or 3 highlights in plain words: what worked, what did not, and how the book stands against both baselines. One week proves little; say so when the gap is small.

The whole message is about 12 lines.
