"""Run from an extracted copy with the locked dependencies installed."""
import json
import os
import platform
import sqlite3
import tempfile
from importlib.metadata import version
from pathlib import Path

if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
    raise SystemExit("Assertions required. Unset PYTHONOPTIMIZE and omit -O.")
for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
    os.environ[name] = "false"

import append_trace
import outcome_trials
import refunds


def main():
    report = dict(python=platform.python_version(), system=platform.system(),
                  sqlite=sqlite3.sqlite_version)
    for name in ("langgraph", "langgraph-checkpoint", "langgraph-checkpoint-sqlite"):
        report[name] = version(name)
    report["append"] = [append_trace.trial(c) for c in (False, True)]
    print("Append control and SIGKILL verified", flush=True)
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for crash in (False, True):
            for strategy in ("none", "amount", "authorization", "local", "shared"):
                r = refunds.trial(Path(tmp), strategy, crash)
                ids = ["R1"]
                if crash and strategy in ("none", "local"):
                    ids.append("R1")
                if strategy != "amount":
                    ids.append("R2")
                assert r["credits"] == [(i, "alice", 10000) for i in ids], r
                assert (r["outcome"] == "PASS") == (ids == ["R1", "R2"])
                routes = ["api", "api"]
                if crash:
                    routes.insert(1, "console" if strategy in ("local", "shared") else "api")
                assert [a[1] for a in r["attempts"]] == routes
                assert [a[0] for a in r["attempts"] if a[3]] == ids
                results.append(r)
                print(strategy, crash, ids, r["outcome"], flush=True)
    report["refunds"] = results
    report["single"] = [outcome_trials.trial(*c) for c in outcome_trials.CASES]
    assert len(report["single"]) == 11
    path = Path("results.json")
    path.write_text(json.dumps(report, indent=2) + "\n")
    print("23 scenarios matched predictions. FAIL denotes a business violation.", path.resolve())


if __name__ == "__main__":
    main()
