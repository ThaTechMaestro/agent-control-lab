"""One authorized $100 refund. Compare application claims with a separate ledger."""
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    auth: str
    status: str


def graph_run(root, mode, phase, worker=0, barrier=None):
    config = {"configurable": {"thread_id": "trial"}}
    db_path = root / "receiver.db"

    def refund(state: State):
        auth = state["auth"]
        done = {"status": "confirmed"}
        if mode in ("receipt", "blind") and phase == "resume":
            # Simulated receiver contract: a receipt proves commit. No receipt
            # never authorizes a retry (it may be late or unavailable).
            if mode == "receipt":
                with sqlite3.connect(db_path) as db:
                    if db.execute("SELECT 1 FROM credits WHERE auth=?", (auth,)).fetchone():
                        return done
            return {"status": "needs_review"}

        with sqlite3.connect(db_path) as db:
            if mode == "atomic":
                db.execute("BEGIN IMMEDIATE")
            if mode in ("check", "atomic"):
                if db.execute("SELECT 1 FROM completed WHERE auth=?", (auth,)).fetchone():
                    return done
            if mode == "read_credit":
                if db.execute("SELECT 1 FROM credits WHERE auth=?", (auth,)).fetchone():
                    return done
            if barrier:
                barrier.wait(timeout=10)  # Both workers reach the write together.
            if phase == "before":
                os._exit(86)
            token = auth if mode == "key" else None
            db.execute("INSERT INTO credits VALUES (?, ?, 'Alice', 10000) "
                       "ON CONFLICT(token) DO NOTHING", (token, auth))
            if mode != "atomic":
                db.commit()
            if phase == "gap":
                os._exit(86)
            if mode in ("check", "atomic"):
                db.execute("INSERT INTO completed VALUES (?) ON CONFLICT DO NOTHING", (auth,))
        if phase == "after":
            os._exit(86)
        return done

    builder = StateGraph(State)
    builder.add_node("refund", refund)
    builder.add_edge(START, "refund")
    builder.add_edge("refund", END)
    with SqliteSaver.from_conn_string(str(root / f"graph-{worker}.db")) as saver:
        graph = builder.compile(checkpointer=saver)
        data = {"auth": "R1", "status": "pending"}
        if phase == "resume":
            saved = graph.get_state(config)
            assert saved.next == ("refund",) and saved.values == data
            data = None
        return graph.invoke(data, config, durability="sync")["status"]


def trial(mode, fault, expected):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with sqlite3.connect(root / "receiver.db") as db:
            db.executescript("""
                CREATE TABLE credits(token TEXT UNIQUE, auth TEXT, person TEXT, cents INTEGER);
                CREATE TABLE completed(auth TEXT PRIMARY KEY);
            """)
            def read():
                return db.execute("SELECT auth, person, cents FROM credits").fetchall()

            initial = None
            if fault == "race":
                gate = Barrier(2)
                with ThreadPoolExecutor(2) as pool:
                    claims = list(pool.map(lambda i: graph_run(root, mode, fault, i, gate), range(2)))
            else:
                result = subprocess.run([sys.executable, __file__, tmp, mode, fault], timeout=30)
                assert result.returncode == 86
                initial = len(read())
                claims = [graph_run(root, mode, "resume")]
            rows = read()
            assert rows == [("R1", "Alice", 10000)] * len(rows)
            actual = (initial, len(rows), claims[0])
            assert actual == expected and len(set(claims)) == 1, (mode, fault, actual)
            print(mode, fault, initial, '->', len(rows), claims, flush=True)
            return dict(strategy=mode, interruption=fault, credits_before_resume=initial,
                        reports=claims, receiver_credits=rows, exactly_one=len(rows) == 1)


CASES = [
    ("read_credit", "after", (1, 1, "confirmed")),
    ("read_credit", "race", (None, 2, "confirmed")),
    ("check", "gap", (1, 2, "confirmed")),
    ("check", "race", (None, 2, "confirmed")),
    ("atomic", "gap", (0, 1, "confirmed")),
    ("atomic", "after", (1, 1, "confirmed")),
    ("key", "after", (1, 1, "confirmed")),
    ("key", "race", (None, 1, "confirmed")),
    ("receipt", "after", (1, 1, "confirmed")),
    ("blind", "after", (1, 1, "needs_review")),
    ("blind", "before", (0, 0, "needs_review")),
]

if __name__ == "__main__":
    graph_run(Path(sys.argv[1]), *sys.argv[2:])
