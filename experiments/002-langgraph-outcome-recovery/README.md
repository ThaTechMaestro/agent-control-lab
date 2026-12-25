# When the refund lands before the checkpoint

A LangGraph workflow confirmed two $100 refunds. Depending on the recovery policy, Alice received $100, $200 or $300 in a simulated ledger. The question for a reviewer is whether each authorization produced exactly one matching credit, even when the retry changed routes.

## Where the duplicate appears

R1 and R2 authorize separate refunds to Alice. The first R1 credit commits. We terminate the worker before the refund node returns. On resume LangGraph schedules that node again. Our code switches from a simulated API to a simulated console. Both write to one SQLite ledger.

| Attempt | Route-specific key | Shared authorization key |
| --- | --- | --- |
| First R1 via API | `api:R1` credited | `R1` credited |
| Recovered R1 via console | **`console:R1` credited again** | `R1` suppressed |
| New R2 via API | `api:R2` credited | `R2` credited |
| Total | $300 | $200 |

Both runs report R1 and R2 confirmed. The receiver enforces uniqueness on the key it receives. Changing the route changes the first policy’s key, so the second insert succeeds. Using the customer and amount as the key goes too far and suppresses R2 in a separate control.

The fallback is scripted in [refunds.py](refunds.py#L21-L39). This tests an application policy under LangGraph recovery. It says nothing about how often a model would pick a fallback. The shared-key result assumes one receiver with a unique constraint and fixed authorization details.

## Reproduce

Use Python 3.12 on macOS or Linux with SQLite and SIGKILL. Tested on macOS. From the repository root, run the commands below. Installation needs package access. The experiments use temporary local files, simulated credits and child processes. No credentials, model or external service are required.

```sh
cd experiments/002-langgraph-outcome-recovery
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python compare.py
```

Expect ledger entries R1, R1, R2 followed by R1, R2. Run the full study from the same directory with

```sh
.venv/bin/python -m unittest -v
.venv/bin/python run.py
```

A successful invocation exits zero after 23 scenarios. A printed FAIL means a predicted business violation occurred. Any unexpected result should stop the runner with a traceback. Use the exit status before trusting results.json, which is replaced only at the end of a run. Run in a fresh directory to avoid stale reports. Keep assertions enabled.

## Read the evidence

1. Open [reference.json](reference.json) alongside your results.json. Under append, inspect the kill snapshot before the resume snapshot. The file already contains ABC. The saved graph still schedules append.
2. Under refunds, compare local and shared with crash true. Each attempts row contains authorization, route, key and whether a credit was applied. Each credits row contains authorization, customer and cents. Compare those rows with graph_confirmations.
3. Under single, compare the two blind cases. The application returned the same answer in two different worlds. The experimenter can inspect a ledger that this recovery policy never reads.
4. See [the investigation](STUDY.md) for what the evidence supports. Platform metadata and trace timing can vary. Compare effects and decisions first.

## Independent review

Please send the Git commit (git rev-parse HEAD), OS, Python version, command exit status and results.json or the first failing assertion. Redact personal paths. Which authorization was duplicated or suppressed? Can you change one assumption that makes the shared-key case fail? A clean reproduction and a counterexample are both useful.

For a quick challenge in a disposable copy, change the shared token in refunds.py from auth to f"{route}:{auth}". The resumed shared case should now fail the ledger assertion. No changes to the expected rows are needed.
