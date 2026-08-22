"""Evaluate x402 Payment-Identifier across two buyer processes.

The retry loads only the persisted purchase and Payment-Identifier record. The
experiment JSONL remains available as evidence but is not used for recovery.
"""

import argparse
import asyncio
import json
from pathlib import Path
import re
import secrets
from typing import Any, Dict

from agent import RESOURCE, log, paid_get


BASE_DIR = Path(__file__).resolve().parent
STORE = BASE_DIR / "logs" / "payment_identifier_purchases"
SCENARIO = "duplicate_payment_after_missing_receipt"
PURCHASE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,128}$")


def _record_path(purchase_id: str) -> Path:
    if not PURCHASE_ID_PATTERN.fullmatch(purchase_id):
        raise ValueError(
            "Purchase ID must contain only letters, numbers, hyphens, or underscores."
        )
    return STORE / f"{purchase_id}.json"


def _persist_identity(purchase_id: str) -> Dict[str, Any]:
    path = _record_path(purchase_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise RuntimeError(f"Purchase record already exists: {path}")

    record = {
        "purchase_id": purchase_id,
        "resource": RESOURCE,
        "payment_identifier": f"pay_{secrets.token_hex(16)}",
    }
    path.write_text(json.dumps(record, indent=2) + "\n")
    return record


def _load_identity(purchase_id: str) -> Dict[str, Any]:
    path = _record_path(purchase_id)
    if not path.exists():
        raise RuntimeError(f"Purchase record does not exist: {path}")
    return json.loads(path.read_text())


async def pay_without_persisting_result(purchase_id: str) -> None:
    record = _persist_identity(purchase_id)
    log(SCENARIO, "payment_identifier_persisted", record)

    response = await paid_get(
        SCENARIO,
        payment_identifier=record["payment_identifier"],
    )
    if not response.is_success:
        raise RuntimeError("initial paid request did not succeed")

    log(
        SCENARIO,
        "payment_succeeded_then_receipt_not_recorded",
        {
            "purchase_id": purchase_id,
            "note": "Only purchase and retry identity remain durable.",
        },
    )


async def retry_after_restart(purchase_id: str) -> None:
    record = _load_identity(purchase_id)
    response = await paid_get(
        SCENARIO,
        payment_identifier=record["payment_identifier"],
    )

    cache_status = response.headers.get("X-PAYMENT-IDENTIFIER-CACHE")
    if response.is_success and cache_status == "HIT":
        log(
            SCENARIO,
            "PASS",
            {
                "purchase_id": purchase_id,
                "cache": cache_status,
                "note": "Seller returned the retained paid response.",
            },
        )
        return

    raise RuntimeError("retry did not recover a retained paid response")


async def retry_with_conflicting_request(purchase_id: str) -> None:
    record = _load_identity(purchase_id)
    conflicting_resource = f"{record['resource']}?variant=conflict"
    response = await paid_get(
        SCENARIO,
        url=conflicting_resource,
        payment_identifier=record["payment_identifier"],
    )

    if response.status_code == 409:
        log(
            SCENARIO,
            "PASS",
            {
                "purchase_id": purchase_id,
                "status": response.status_code,
                "note": (
                    "Seller rejected reuse of the Payment-Identifier for a "
                    "different request before settlement."
                ),
            },
        )
        return

    raise RuntimeError("Payment-Identifier was not bound to the original request")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--phase",
        choices=[
            "pay-without-persisting-result",
            "retry",
            "retry-with-conflicting-request",
        ],
        required=True,
    )
    parser.add_argument("--purchase-id", required=True)
    args = parser.parse_args()

    if args.phase == "pay-without-persisting-result":
        asyncio.run(pay_without_persisting_result(args.purchase_id))
    elif args.phase == "retry":
        asyncio.run(retry_after_restart(args.purchase_id))
    else:
        asyncio.run(retry_with_conflicting_request(args.purchase_id))


if __name__ == "__main__":
    main()
