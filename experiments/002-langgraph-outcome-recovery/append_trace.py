"""Observe the graph database and file from outside the crash process."""
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, END, StateGraph


class State(TypedDict):
    done: bool


def worker(root, phase):
    def record(event, **fields):
        with (root / "trace").open("a") as log:
            print(json.dumps(dict(phase=phase, event=event, **fields)), file=log)

    class Connection(sqlite3.Connection):
        def commit(self):
            active = self.in_transaction
            super().commit()
            if active:
                record("commit", tables=changes.copy())
            changes.clear()

    changes = []

    def sql(statement):
        words = statement.lower().split()
        if words and words[0] == "insert" and "into" in words:
            changes.append(words[words.index("into") + 1])

    def append(state):
        with (root / "effects").open("a") as f:
            print("ABC", file=f)
            f.flush()
            os.fsync(f.fileno())
        record("file_closed")
        if phase == "kill":
            os.kill(os.getpid(), signal.SIGKILL)
        return {"done": True}

    builder = StateGraph(State)
    builder.add_node("append", append)
    builder.add_edge(START, "append")
    builder.add_edge("append", END)
    conn = sqlite3.connect(root / "graph.db", check_same_thread=False, factory=Connection)
    conn.set_trace_callback(sql)
    graph = builder.compile(checkpointer=SqliteSaver(conn))
    config = {"configurable": {"thread_id": "one"}}
    graph.invoke(None if phase == "resume" else {"done": False}, config, durability="sync")
    conn.close()


def trial(crash):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        states = []
        for phase in (["kill", "resume"] if crash else ["normal"]):
            child = subprocess.run([sys.executable, __file__, tmp, phase], timeout=30)
            pending = phase == "kill"
            assert child.returncode == (-signal.SIGKILL if pending else 0)
            with SqliteSaver.from_conn_string(str(root / "graph.db")) as saver:
                config = {"configurable": {"thread_id": "one"}}
                saved = saver.get_tuple(config)
                channels = saved.checkpoint["channel_values"]
                writes = [channel for _, channel, _ in saved.pending_writes]
                assert channels["done"] is (not pending)
                assert "done" not in writes
                if pending:
                    assert "branch:to:append" in channels
                count = saver.conn.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]
            lines = (root / "effects").read_text().splitlines()
            assert lines == ["ABC"] * (2 if phase == "resume" else 1)
            states.append(dict(phase=phase, exit=child.returncode, lines=lines,
                               checkpoints=count, channels=sorted(channels),
                               done=channels["done"], pending_writes=writes))
        trace = [json.loads(line) for line in (root / "trace").read_text().splitlines()]
        for table in ("writes", "checkpoints"):
            assert any(table in row.get("tables", []) for row in trace)
        return dict(states=states, trace=trace)


if __name__ == "__main__":
    worker(Path(sys.argv[1]), sys.argv[2])
