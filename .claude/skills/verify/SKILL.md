---
name: verify
description: Run the pipelines on sample data in a temp copy and open the dashboard in a real browser. Use after changing pipeline/ or docs/*.html, or when asked to verify a change.
---

Run this from the repo root:

```bash
bash .claude/skills/verify/run.sh
```

It copies the repo to a temp folder, runs both pipelines on the saved sample data, serves `docs/` and opens every tab in Chromium. It exits 1 if a pipeline fails, a table is empty or a page throws an error, and it prints where the screenshots are.

Then:

1. Look at the screenshots of the pages your change affects. The script can't tell whether a number is right or a layout is broken.
2. If you changed a parser or a formula, pick one ticker, work out the expected value by hand from `fixtures/`, and compare it with the page.
3. Report what you ran, what you saw and what you couldn't check. Live data from Fundamentus, Finnhub, BCB and the Treasury is never covered, because this uses saved data.

If Playwright is missing, say that the browser check didn't run instead of replacing it with `check.sh`, which never opens the pages.
