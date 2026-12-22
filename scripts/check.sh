#!/bin/bash
# Runs every check offline. Exits 1 if anything fails.
# The sample-data pipelines overwrite docs/ and data/, so they run in a temp copy.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
root=$PWD
unset FINNHUB_KEY   # nothing here may call the real API
export PYTHONDONTWRITEBYTECODE=1

tmp=$(mktemp -d) || exit 1
trap 'rm -rf "$tmp"' EXIT
tar --exclude=./.git -cf - . | tar -xf - -C "$tmp" || exit 1

failed=()
run() {
  local name=$1; shift
  echo "== $name"
  if "$@"; then echo "   ok"; else echo "   FAILED: $name"; failed+=("$name"); fi
}

# Only the bot may change these files; a PR that does would publish wrong data.
generated=(docs/data.json docs/history.json docs/reits.json data/history.jsonl)
generated_data_unchanged() {
  local base changed
  if ! base=$(git -C "$root" merge-base origin/main HEAD 2>/dev/null); then
    if [ "${CI:-}" = "true" ]; then echo "can't find origin/main to compare with"; return 1; fi
    echo "   note: no common commit with origin/main, comparing with HEAD only"
    base=HEAD
  fi
  changed=$(git -C "$root" diff --name-only "$base" -- "${generated[@]}") || return 1
  [ -z "$changed" ] && return 0
  echo "these generated files differ from main:"; echo "$changed"
  return 1
}

# Same limits as the health checks in run.py and run_reits.py, which run.py
# skips for sample data.
sample_output_is_healthy() {
  python3 - <<'PY'
import json
load = lambda p: json.load(open(p, encoding="utf-8"))
d, r = load("docs/data.json"), load("docs/reits.json")
s = d["saude"]
days = [json.loads(l)["data"] for l in open("data/history.jsonl", encoding="utf-8")]
checks = {
    "at least 400 ações": s["n_acoes"] >= 400,
    "at least 200 FIIs": s["n_fiis"] >= 200,
    "at least 30 valid US stocks": s["us_validos"] >= 30,
    "at most 20% of ações without a price": s["null_preco_acoes"] <= 0.2,
    "at least 40 valid REITs": r["saude"]["validos"] >= 40,
    "one history entry per day": len(days) == len(set(days)),
    "dashboard history ends on the same day": load("docs/history.json")[-1]["data"] == days[-1],
}
bad = [name for name, ok in checks.items() if not ok]
for name in bad:
    print("not true:", name)
raise SystemExit(bool(bad))
PY
}

run "generated data unchanged" generated_data_unchanged
cd "$tmp" || exit 1
run "stock and FII formulas" python3 pipeline/test_analyze.py
run "REIT formulas" python3 pipeline/test_reits.py
run "main pipeline on sample data" python3 pipeline/run.py --fixtures fixtures/
run "REIT pipeline on sample data" python3 pipeline/run_reits.py --fixtures fixtures/
run "sample output is healthy" sample_output_is_healthy
if compgen -G "tests/acceptance/test_*.py" > /dev/null; then
  run "acceptance tests" python3 -m unittest discover -s tests/acceptance -v
fi

echo
if [ ${#failed[@]} -gt 0 ]; then
  echo "FAILED (${#failed[@]}):"; printf '  - %s\n' "${failed[@]}"; exit 1
fi
echo "All checks passed."
