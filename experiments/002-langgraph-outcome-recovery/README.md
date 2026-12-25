# How two $100 refunds became $300

A LangGraph workflow confirmed two authorized refunds of $100 each. When the worker crashed and the application retried through a different route, the simulated ledger credited the first refund twice.

## Where the records diverge

Alice has two separate refund authorizations, `R1` and `R2`. For each one, the graph runs a single [refund node](refunds.py#L41-L55). During the first attempt at `R1`, the worker exits after the receiver commits the credit but before the node returns.

![The worker exits after the API credits $100. The checkpoint still shows R1 pending, so the resumed worker retries through the console.](workflow.svg)

When the application resumes the same LangGraph thread, the checkpoint still lists `refund` as pending. The node runs again, and [the application switches from the simulated API to the console](refunds.py#L21-L39). Both routes write to the same SQLite ledger, which rejects repeated keys.

## What makes a retry look new?

![Of $200 authorized, the route and authorization key pays $300 by repeating R1, the customer and amount key pays $100 by suppressing R2, and the authorization key pays $200.](recovery.svg)

With the route in the key, the ledger accepts `console:R1` even though it already recorded `api:R1`. Keeping the key stable across routes lets the ledger recognize the retry and still accept `R2`. A third policy keyed refunds by customer and amount, which suppressed the second legitimate refund and left Alice with just $100.

**Test both sides of the rule.** A retry must preserve the original authorization, and a new authorization must remain distinct even when the recipient and amount match. Check the ledger for one matching credit per authorization. In this experiment the application reports success even when an insert is skipped, so its confirmations alone cannot tell you who got paid.

## Reproduce the comparison

From the repository root, use Python 3.12 on macOS or Linux. The experiment runs locally with simulated credits and a scripted route change, so you need no model or payment credentials.

```sh
cd experiments/002-langgraph-outcome-recovery
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python compare.py
```

Look for the two lines beginning with `Ledger credited`. The route-specific run shows `['R1', 'R1', 'R2']` and the shared-key run shows `['R1', 'R2']`, even though both report the same graph confirmations.

## Verify the full study

The [investigation](STUDY.md) traces the SQLite checkpoint writes and covers concurrent attempts, missing receipts and crashes on either side of a commit. Run the six unit tests and 23 scenarios from the same directory.

```sh
.venv/bin/python -m unittest -v
.venv/bin/python run.py
```

A printed `FAIL` marks a predicted business violation. Check that the runner exits with status zero before comparing the new `results.json` with [the reference run](reference.json). Under `refunds`, compare `attempts`, `credits` and `graph_confirmations` for the `local` and `shared` cases with `crash` set to `true`.

<details>
<summary>Independent review and counterexample</summary>

The reference run used macOS and Python 3.12.7. The tests terminate child processes deliberately, including one with SIGKILL. Keep Python assertions enabled.

To challenge the shared-key result, change the `shared` value in [refunds.py](refunds.py#L25) from `auth` to `f"{route}:{auth}"` in a disposable copy. Run `compare.py` again. The second run should now credit R1 twice and fail its assertion.

When reporting a discrepancy, include the commit from `git rev-parse HEAD`, OS, Python version, exit status and the first failing assertion or results file. Redact personal paths.

</details>
