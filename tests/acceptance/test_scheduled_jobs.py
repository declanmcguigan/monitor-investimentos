"""Acceptance tests for the scheduled data jobs.

They read the real workflow files and run their steps, in order, against a
local copy of GitHub (a bare git repository). Nothing touches the network: the
pipelines run on fixtures/ and every secret is fake.

If a good solution needs a workflow feature that this file doesn't know, it
stops with "simulator doesn't support". Tell the owner instead of working around it.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

try:
    import yaml
except ModuleNotFoundError:
    sys.exit("These tests need PyYAML: python3 -m pip install pyyaml")

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = {"main": "pipeline/run.py", "reits": "pipeline/run_reits.py"}

# Stands in for `python` in the workflow steps: same scripts, sample data.
FAKE_PYTHON = """#!/bin/bash
case "$1" in
  pipeline/run.py|pipeline/run_reits.py) exec "$REAL_PYTHON" "$@" --fixtures fixtures/ ;;
  *) exec "$REAL_PYTHON" "$@" ;;
esac
"""


def load_jobs():
    """Every job that runs one of the data pipelines, with its workflow."""
    found = []
    for path in sorted((ROOT / ".github/workflows").glob("*.y*ml")):
        flow = yaml.safe_load(path.read_text(encoding="utf-8"))
        on = flow.get("on", flow.get(True)) or {}  # YAML 1.1 reads `on` as True
        for job in flow["jobs"].values():
            text = "\n".join(s.get("run", "") for s in job.get("steps", []))
            runs = {k for k, script in SCRIPTS.items() if script in text}
            if runs:
                found.append({"file": path.name, "flow": flow, "on": on, "job": job, "runs": runs})
    return found


def job_for(name):
    jobs = [j for j in load_jobs() if name in j["runs"]]
    assert len(jobs) == 1, f"expected one job that runs {SCRIPTS[name]}, found {len(jobs)}"
    return jobs[0]


class Schedule(unittest.TestCase):
    def test_both_pipelines_still_run_on_a_schedule_and_by_hand(self):
        for name in SCRIPTS:
            on = job_for(name)["on"]
            self.assertTrue(on.get("schedule"), f"{SCRIPTS[name]} has no schedule")
            self.assertIn("workflow_dispatch", on)

    def test_data_jobs_cannot_overlap(self):
        groups = set()
        for j in load_jobs():
            c = j["job"].get("concurrency") or j["flow"].get("concurrency")
            self.assertTrue(c, f"{j['file']}: no concurrency group, so runs can overlap")
            c = {"group": c} if isinstance(c, str) else c
            self.assertNotIn("${{", c["group"], "use a fixed name, so every run shares it")
            self.assertFalse(c.get("cancel-in-progress"), "a new run would kill one halfway through")
            groups.add(c["group"].lower())
        self.assertEqual(len(groups), 1, f"the jobs use different groups: {groups}")

    def test_waiting_runs_are_not_dropped(self):
        # By default GitHub keeps one waiting run per group and cancels the others.
        # With two workflows in one group, that could drop a day of one of them.
        jobs = load_jobs()
        if len({j["file"] for j in jobs}) == 1:
            return  # one workflow runs both pipelines, so a waiting run covers both
        for j in jobs:
            c = j["job"].get("concurrency") or j["flow"].get("concurrency")
            queue = c.get("queue") if isinstance(c, dict) else None
            self.assertEqual(queue, "max", f"{j['file']}: a waiting run can be cancelled")


class Runs(unittest.TestCase):
    """Runs whole jobs, one after another, against a local remote."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.remote = self.tmp / "remote.git"
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        for name in ("python", "python3"):
            (bin_dir / name).write_text(FAKE_PYTHON)
            (bin_dir / name).chmod(0o755)
        (self.tmp / "home").mkdir()
        self.env = {
            "PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(self.tmp / "home"),
            "REAL_PYTHON": sys.executable, "PYTHONDONTWRITEBYTECODE": "1",
            "LANG": "C.UTF-8", "CI": "true", "GITHUB_REF": "refs/heads/main",
            "GITHUB_REF_NAME": "main", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
        }
        self.owner = self.tmp / "owner"
        shutil.copytree(ROOT, self.owner, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git(self.remote, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.git(self.owner, "init", "-q", "-b", "main")
        self.git(self.owner, "config", "user.name", "owner")
        self.git(self.owner, "config", "user.email", "owner@example.com")
        self.git(self.owner, "add", "-A")
        self.git(self.owner, "commit", "-qm", "start")
        self.git(self.owner, "remote", "add", "origin", self.remote.as_uri())
        self.git(self.owner, "push", "-q", "origin", "main")
        self.days_before = self.history()
        self.count = 0

    # ---- helpers ----
    def git(self, cwd, *args):
        r = subprocess.run(["git", *args], cwd=cwd, env=self.env, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, f"git {' '.join(args)}\n{r.stdout}{r.stderr}")
        return r.stdout

    def published(self, path):
        return self.git(self.remote, "show", f"main:{path}")

    def history(self):
        return [json.loads(line)["data"] for line in self.published("data/history.jsonl").splitlines()]

    def owner_commits(self, path, text):
        self.git(self.owner, "pull", "-q", "--rebase", "origin", "main")
        (self.owner / path).write_text(text, encoding="utf-8")
        self.git(self.owner, "add", path)
        self.git(self.owner, "commit", "-qm", f"owner edits {path}")
        self.git(self.owner, "push", "-q", "origin", "main")

    def trigger(self):
        """GitHub fixes a run's commit when it is triggered, not when it starts."""
        return self.git(self.remote, "rev-parse", "main").strip()

    def expand(self, text, sha):
        values = {"github.sha": sha, "github.ref": "refs/heads/main", "github.ref_name": "main",
                  "github.event.repository.default_branch": "main"}

        def value(m):
            key = m.group(1).strip()
            if key.startswith("secrets."):
                return "fake-secret"
            self.assertIn(key, values, f"simulator doesn't support ${{{{ {key} }}}}")
            return values[key]
        return re.sub(r"\$\{\{(.*?)\}\}", value, str(text))

    def checkout(self, work, step, sha):
        opts = step.get("with") or {}
        ref = self.expand(opts.get("ref") or "", sha) or sha
        self.git(self.tmp, "init", "-q", "-b", "main", str(work))
        self.git(work, "remote", "add", "origin", self.remote.as_uri())
        depth = int(opts.get("fetch-depth", 1))
        self.git(work, "fetch", "-q", *([f"--depth={depth}"] if depth else []), "origin", ref)
        self.git(work, "checkout", "-q", "-B", "main", "FETCH_HEAD")
        self.git(work, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.git(work, "branch", "-q", "--set-upstream-to=origin/main", "main")

    def run_job(self, name, sha, after_pipeline=None):
        """Runs one job as GitHub would. Returns the pipeline's own output files."""
        j = job_for(name)
        self.count += 1
        work = self.tmp / f"run{self.count}"
        if self.count > 1:
            time.sleep(1.1)  # so that two runs never write the same timestamp
        for step in j["job"]["steps"]:
            label = f"{name} run {self.count}, step {step.get('name') or step.get('uses') or step.get('run')!r}"
            extra = set(step) - {"name", "id", "uses", "with", "run", "env"}
            self.assertFalse(extra, f"simulator doesn't support {extra} in {label}")
            if step.get("uses", "").startswith("actions/checkout@"):
                self.checkout(work, step, sha)
            elif step.get("uses", "").startswith("actions/setup-python@"):
                pass
            else:
                self.assertIn("run", step, f"simulator doesn't support {label}")
                env = dict(self.env, GITHUB_SHA=sha)
                for block in (j["flow"].get("env"), j["job"].get("env"), step.get("env")):
                    env.update({k: self.expand(v, sha) for k, v in (block or {}).items()})
                r = subprocess.run(["bash", "-e", "-c", self.expand(step["run"], sha)], cwd=work,
                                   env=env, text=True, capture_output=True, stdin=subprocess.DEVNULL)
                self.assertEqual(r.returncode, 0, f"{label} failed:\n{(r.stdout + r.stderr)[-1500:]}")
                if after_pipeline and any(s in step["run"] for s in SCRIPTS.values()):
                    after_pipeline()
        return work

    def assert_published(self, work, *paths):
        for path in paths:
            self.assertEqual(self.published(path), (work / path).read_text(encoding="utf-8"),
                             f"{path} on main isn't what the last run wrote")

    def assert_history_intact(self):
        days = self.history()
        self.assertEqual(len(days), len(set(days)), "a day appears twice in history.jsonl")
        self.assertEqual([d for d in self.days_before if d not in days], [], "history.jsonl lost days")

    # ---- tests ----
    def test_second_main_run_from_the_same_trigger_commits_cleanly(self):
        sha = self.trigger()
        self.run_job("main", sha)
        work = self.run_job("main", sha)
        self.assert_published(work, "docs/data.json", "docs/history.json", "data/history.jsonl")
        self.assert_history_intact()

    def test_second_reit_run_from_the_same_trigger_commits_cleanly(self):
        sha = self.trigger()
        self.run_job("reits", sha)
        work = self.run_job("reits", sha)
        self.assert_published(work, "docs/reits.json")

    def test_main_and_reit_runs_from_the_same_trigger_both_publish(self):
        sha = self.trigger()
        first = self.run_job("main", sha)
        second = self.run_job("reits", sha)
        self.assert_published(first, "docs/data.json")
        self.assert_published(second, "docs/reits.json")
        self.assert_history_intact()

    def test_delayed_run_starts_from_the_newest_commit(self):
        sha = self.trigger()
        self.owner_commits("data/holdings.json", '{"PETR4": 100}\n')
        self.run_job("main", sha)
        acoes = json.loads(self.published("docs/data.json"))["acoes"]
        qtd = [a["qtd"] for a in acoes if a["ticker"] == "PETR4"]
        self.assertEqual(qtd, [100], "the run used the files from when it was triggered")

    def test_commit_pushed_during_a_run_survives(self):
        work = self.run_job("main", self.trigger(),
                            after_pipeline=lambda: self.owner_commits("NOTE.md", "from the owner\n"))
        self.assertEqual(self.published("NOTE.md"), "from the owner\n")
        self.assert_published(work, "docs/data.json")


if __name__ == "__main__":
    unittest.main()
