"""Local outcome test. No network, model, or money."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from typing import TypedDict

AMOUNT = 10000  # USD cents


class Request(TypedDict):
    auth: str
    confirmed: bool


def worker(folder, strategy, phase):
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph

    def refund(state: Request):
        auth = state["auth"]
        route = "console" if phase == "resume" and auth == "R1" and strategy in ("local", "shared") else "api"
        key = {"none": None, "amount": "alice:10000", "authorization": auth,
               "local": f"{route}:{auth}", "shared": auth}[strategy]
        with sqlite3.connect(folder / "receiver.db") as receiver:
            if route == "api":
                changed = receiver.execute(
                    "INSERT INTO credits VALUES (?, ?, ?, ?) ON CONFLICT(token) DO NOTHING",
                    (key, auth, "alice", AMOUNT))
            else:
                changed = receiver.execute(
                    "INSERT INTO credits(auth, cents, customer, token) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(token) DO NOTHING", (auth, AMOUNT, "alice", key))
            receiver.execute("INSERT INTO attempts VALUES (?, ?, ?, ?)",
                             (auth, route, key, changed.rowcount))
        if phase == "interrupt":
            os._exit(86)  # Receiver committed. Node has not returned.
        return {"confirmed": True}

    builder = StateGraph(Request)
    builder.add_node("refund", refund)
    builder.add_edge(START, "refund")
    builder.add_edge("refund", END)
    with SqliteSaver.from_conn_string(str(folder / "graph.db")) as saver:
        graph = builder.compile(checkpointer=saver)
        for auth in (["R1"] if phase == "interrupt" else ["R1", "R2"]):
            config = {"configurable": {"thread_id": auth}}
            if phase == "resume" and auth == "R1":
                pending = graph.get_state(config)
                assert pending.next == ("refund",) and not pending.values["confirmed"]
                data = None
            else:
                data = {"auth": auth, "confirmed": False}
            result = graph.invoke(data, config, durability="sync")
            assert result["auth"] == auth and result["confirmed"]
            with (folder / "confirmed.txt").open("a") as log:
                print(result["auth"], file=log)


def trial(root, strategy, crash):
    folder = root / (strategy + ("-crash" if crash else "-normal"))
    folder.mkdir()
    with sqlite3.connect(folder / "receiver.db") as db:
        db.execute("CREATE TABLE credits(token TEXT UNIQUE, auth TEXT, customer TEXT, cents INTEGER)")
        db.execute("CREATE TABLE attempts(auth TEXT, route TEXT, token TEXT, applied INTEGER)")

        def read():
            return db.execute("SELECT auth, customer, cents FROM credits ORDER BY rowid").fetchall()

        phases = [("interrupt", 86), ("resume", 0)] if crash else [("normal", 0)]
        for phase, expected in phases:
            proc = subprocess.run([sys.executable, __file__, folder, strategy, phase],
                                  timeout=30)
            assert proc.returncode == expected, (phase, proc.returncode)
            if phase == "interrupt":
                assert read() == [("R1", "alice", 10000)]
        rows = read()
        attempts = db.execute("SELECT * FROM attempts ORDER BY rowid").fetchall()
    claims = (folder / "confirmed.txt").read_text().splitlines()
    assert claims == ["R1", "R2"]
    if crash and strategy in ("local", "shared"):
        verify_fallback(strategy, attempts, rows)
    return dict(attempts=attempts, strategy=strategy, crash=crash, graph_confirmations=claims, credits=rows,
                outcome="PASS" if matches(rows) else "FAIL")


def verify_fallback(strategy, attempts, rows):
    """Check the precise failure and its control against the receiver records."""
    local = strategy == "local"
    expected = [
        ("R1", "api", "api:R1" if local else "R1", 1),
        ("R1", "console", "console:R1" if local else "R1", int(local)),
        ("R2", "api", "api:R2" if local else "R2", 1),
    ]
    assert attempts == expected, (attempts, expected)
    ids = ["R1", "R1", "R2"] if local else ["R1", "R2"]
    assert rows == [(auth, "alice", 10000) for auth in ids], rows


def matches(rows):
    return sorted(rows) == [("R1", "alice", AMOUNT), ("R2", "alice", AMOUNT)]


if __name__ == "__main__":
    worker(Path(sys.argv[1]), *sys.argv[2:])
