# Monitor de investimentos

Run `bash scripts/check.sh` before you call work done. It takes under a minute and needs no network or key. The acceptance tests in it need PyYAML.

- Don't run `run.py` or `run_reits.py` with `--fixtures` in this checkout, although README.md and SETUP.md suggest it. They overwrite the real files in `docs/` and `data/` with sample data. `check.sh` and the `verify` skill run them in a temp copy.
- Leave `docs/data.json`, `docs/history.json`, `docs/reits.json` and `data/history.jsonl` to the bot. `docs/` on `main` is the live site, so a merged change to them is published straight away.
- When a health check stops a run ("FALHA DE SAÚDE", "<40/50"), find out why the source returned less data. The check is what keeps the last good data online, so lowering its limits would publish bad data.
- Change formulas and thresholds in `analyze.py` and `analyze_reits.py` only when the task asks for it. The owner makes investment decisions from the verdicts, and the saved history is only comparable while the rules stay the same.
- Dividend yields and spreads are fractions for stocks and FIIs (0.065) but percentage points for REITs (6.5). Mixing them up gives plausible-looking wrong verdicts instead of an error.
- Both data workflows share one Finnhub key with a limit of 60 calls a minute, and each uses nearly all of it. Two at once get HTTP 429 and lose data.
- PR checks don't run the data workflows, so a mistake in one first shows up in the next weekday run. Say in the PR what you couldn't test.
- Use only Python's standard library. The workflows have no install step, so an import from outside it breaks the daily run.
