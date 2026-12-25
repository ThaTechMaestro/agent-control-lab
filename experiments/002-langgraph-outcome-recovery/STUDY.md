# What survives between a credit and a checkpoint?

The receiver commits a simulated credit. The worker exits before the node returns. On restart, what evidence allows the application to decide whether another attempt is safe?

## Observe the gap

The append control writes ABC once. In the interrupted run a child flushes the file, calls fsync, closes it and sends itself SIGKILL. A separate process opens the SQLite saver before recovery. The latest checkpoint has done=false, a branch to append and no pending writes. The file already has one line. A new worker invokes the graph with None on the same thread ID and the same database.

| Observation | Checkpoint rows | Saved done | ABC lines |
|---|---:|---|---:|
| Uninterrupted finish | 3 | true | 1 |
| After kill, before resume | 2 | false | 1 |
| After resume | 3 | true | 2 |

All invocations request synchronous durability. In append_trace.py the SQLite callback records INSERT targets. The connection logs each active transaction after commit returns. The interrupted trace shows a checkpoint commit, two writes in one commit, another checkpoint commit, then file closure. On resume the file closes again before a writes commit and a checkpoint commit. The reopened database provides a separate check on the trace. An earlier writes row alone cannot establish node completion.

Source map for the inspected [Pregel loop](https://github.com/langchain-ai/langgraph/blob/97320843fe78b93bd5290ce366841ff9850bf379/libs/langgraph/langgraph/pregel/_loop.py#L1064) and [SQLite saver](https://github.com/langchain-ai/langgraph/blob/97320843fe78b93bd5290ce366841ff9850bf379/libs/checkpoint-sqlite/langgraph/checkpoint/sqlite/__init__.py#L387). The synchronous loop binds put_writes and orders checkpoint saves through _checkpointer_put_after_previous. SqliteSaver.put inserts into checkpoints at line 426. put_writes selects a writes statement at lines 463–465. The cursor context commits at line 188. These two source files matched the installed packages byte for byte. The file append and the receiver credit each sit outside that transaction.

## Change only the recovery key

R1 and R2 independently authorize Alice to receive $100 each. R1 is interrupted after the receiver transaction commits and before the node returns. The child exits with code 86. On restart the graph reports refund pending. R2 arrives separately after R1 resumes. Every row below produced application confirmations for both authorizations.

| Receiver key | Normal ledger | Interrupted ledger |
|---|---|---|
| None | R1, R2 | R1, R1, R2 |
| Customer and amount | R1 | R1 |
| Authorization, same route | R1, R2 | R1, R2 |
| Route plus authorization, fallback | R1, R2 | R1, R1, R2 |
| Authorization shared across routes, fallback | R1, R2 | R1, R2 |

In the last two interrupted runs the script uses an API-style insert, then a console-style insert for recovery. Both are local SQL adapters to one ledger. The route names and decision to switch are scripted. Both runs attempt R1 via API, R1 via console and R2 via API. The application supplies the token and the ledger enforces uniqueness. LangGraph supplies the saved state. A route-specific key admits the second R1. A shared key collides with the first R1 while allowing R2. The amount key suppresses R2 even without a crash. The demo deliberately treats a conflict as confirmation. The shared key works here because both routes consult one ledger. Two providers with independent key stores could each accept R1.

## Challenge the explanation

Eleven single-authorization trials separate recovery from contention. A race uses two graph databases sharing one receiver and a barrier before insertion. It tests competing workers, without concurrent writes to the same graph thread.

| Policy | Interruption or schedule | Final credits | Report |
|---|---|---:|---|
| Read credit first | After commit / race | 1 / 2 | confirmed |
| Separate completion marker | Between commits / race | 2 / 2 | confirmed |
| Credit and marker in one transaction | Before commit / after commit | 1 / 1 | confirmed |
| Unique authorization | After commit / race | 1 / 1 | confirmed |
| Read authoritative receipt | After commit | 1 | confirmed |
| Hold without lookup | Before commit / after commit | 0 / 1 | needs_review |

The atomic trial loses its uncommitted insert on exit. The separate-marker trial preserves a credit without the marker. In the blind cases, withholding a retry avoids a duplicate but leaves one authorization unfulfilled in the before-commit case. The receipt trial assumes a matching authoritative row suffices for the fixed payload.

## Engineering decision

Carry the authorization across recovery paths. Verify the recipient, amount and number of effects against the receiver. A real integration also needs a rule for conflicting payloads, key expiry and unavailable receipts. Where the receiver cannot distinguish attempts, preserve uncertainty for review.

This is a controlled demonstration of application recovery under process loss. It establishes neither a LangGraph defect nor a universal exactly-once guarantee. No power loss, remote delivery, model decisions, independent providers or production failure rates were measured. The [Codex investigation](https://abubakar-yusuf.com/blog/what-survives-an-aborted-tool-call/) used different tasks and policies. These observations cannot rank the two runtimes.
