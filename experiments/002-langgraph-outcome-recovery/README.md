# How two $100 refunds became $300

A LangGraph workflow confirmed two authorized refunds of $100 each. When the worker crashed and the application retried through a different route, the simulated ledger credited the first refund twice.

![After a crash, changing the first refund’s key from api:R1 to console:R1 produces three credits totaling $300. Reusing R1 produces two credits totaling $200.](recovery.svg)

## Why the retry went through

The first refund (`R1`) reached the ledger before the worker died. When LangGraph resumed, its checkpoint still showed the refund node as pending, so the node ran again. This time [the application switched from the API to the console](refunds.py#L21-L39).

Both routes use one SQLite ledger that rejects repeated keys. With the route embedded in the key, the ledger saw `console:R1` as a new request even though it had already accepted `api:R1`. Reusing `R1` across both routes let the ledger recognize the retry while still accepting the second refund, `R2`.

**Give each authorized refund its own key and carry it across every retry.** A separate control used the customer and amount as the key and paid only $100 because both legitimate refunds looked identical.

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

The [investigation](STUDY.md) traces the SQLite checkpoint writes and covers concurrent attempts, missing receipts and crashes on either side of a commit. Run the four unit tests and 23 scenarios from the same directory.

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
