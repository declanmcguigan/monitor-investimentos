# Review instructions

## What Important means here

The owner makes investment decisions from this dashboard, so a wrong number is worse than a missing one. Important means the change could:

- show a wrong price, yield, spread or verdict, including by mixing fractions (stocks, FIIs) with percentage points (REITs)
- publish bad or sample data, or weaken a health check that would have stopped it
- stop the daily data runs, make them overlap, or lose entries from `data/history.jsonl`
- expose the Finnhub key or the bot's deploy key, including in logs or error messages
- put real positions in `data/holdings.json`, because this repo is public

Anything else is a Nit.

## Evidence

Give the file and line for every finding, and the input or sequence of events that makes it fail. Leave out what you can't back up that way.

## Limits

- Report at most five Nits.
- Skip what `scripts/check.sh` already checks, and the contents of the generated data files.

## Always check

- Changes to formulas or thresholds that the PR description doesn't mention
- Changes to `scripts/check.sh`, `.github/workflows/`, `.claude/` or `tests/acceptance/` that make a check easier to pass
- For workflow changes, what happens when a run starts late, overlaps another one or finds newer commits on `main`
