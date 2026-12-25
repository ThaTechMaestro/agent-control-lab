"""Run only the route-switch experiment and its shared-key control."""
import tempfile
from pathlib import Path

from run import refunds


def main():
    with tempfile.TemporaryDirectory() as root:
        for strategy, expected in (("local", [1, 1, 1]), ("shared", [1, 0, 1])):
            result = refunds.trial(Path(root), strategy, crash=True)
            print(f"\n{strategy} keys")
            for auth, route, key, applied in result["attempts"]:
                print(f"{auth}  {route:7}  {key:12}  {'credited' if applied else 'suppressed'}")
            print("Graph confirmed", result["graph_confirmations"])
            print("Ledger credited", [row[0] for row in result["credits"]])
            assert [row[3] for row in result["attempts"]] == expected
            assert [row[1] for row in result["attempts"]] == ["api", "console", "api"]
            assert result["outcome"] == ("FAIL" if strategy == "local" else "PASS")


if __name__ == "__main__":
    main()
