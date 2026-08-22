"""
Experiment 001: x402 Control Gap Tests

Usage:
  python agent.py --test a
  python agent.py --test b
  python agent.py --test c
"""

import argparse
import asyncio
import base64
import copy
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import httpx
from dotenv import load_dotenv
from eth_account import Account
from eth_utils import to_checksum_address

try:
    from eth_account.messages import encode_typed_data
except ImportError:  # pragma: no cover - compatibility with older eth-account
    encode_typed_data = None
    from eth_account.messages import encode_structured_data


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

SELLER_URL = os.getenv("SELLER_URL", "http://localhost:4021").rstrip("/")
RESOURCE = f"{SELLER_URL}/resource"
LOG_FILE = BASE_DIR / "logs" / "results.jsonl"

PAYMENT_REQUIRED_HEADER = "PAYMENT-REQUIRED"
PAYMENT_SIGNATURE_HEADER = "PAYMENT-SIGNATURE"
PAYMENT_RESPONSE_HEADER = "PAYMENT-RESPONSE"
PAYMENT_IDENTIFIER_EXTENSION = "payment-identifier"
PAYMENT_IDENTIFIER_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{16,128}$")

AUTHORIZATION_TYPES = {
    "TransferWithAuthorization": [
        {"name": "from", "type": "address"},
        {"name": "to", "type": "address"},
        {"name": "value", "type": "uint256"},
        {"name": "validAfter", "type": "uint256"},
        {"name": "validBefore", "type": "uint256"},
        {"name": "nonce", "type": "bytes32"},
    ]
}


def log(test: str, event: str, data: Dict[str, Any]) -> None:
    LOG_FILE.parent.mkdir(exist_ok=True)
    entry = {"test": test, "event": event, **data}
    print(json.dumps(entry, default=str))
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(entry, default=str) + "\n")


def _b64_json(value: Dict[str, Any]) -> str:
    raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def _decode_b64_json(value: str) -> Dict[str, Any]:
    return json.loads(base64.b64decode(value).decode("utf-8"))


def _get_header(headers: httpx.Headers, name: str) -> Optional[str]:
    return headers.get(name) or headers.get(name.lower())


def _parse_payment_required(response: httpx.Response) -> Dict[str, Any]:
    header = _get_header(response.headers, PAYMENT_REQUIRED_HEADER)
    if header:
        return _decode_b64_json(header)

    try:
        body = response.json()
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"402 response did not contain JSON payment requirements: {exc}") from exc

    if not isinstance(body, dict) or "accepts" not in body:
        raise RuntimeError(f"402 response was JSON but not an x402 payment requirement: {body!r}")
    return body


def _chain_id(network: str) -> int:
    family, _, chain = network.partition(":")
    if family != "eip155" or not chain:
        raise RuntimeError(f"Unsupported network {network!r}; this experiment handles EVM CAIP-2 only")
    return int(chain)


def _signable_message(typed_data: Dict[str, Any]):
    if encode_typed_data is not None:
        return encode_typed_data(full_message=typed_data)
    return encode_structured_data(primitive=typed_data)


def _apply_payment_identifier(
    payload: Dict[str, Any], payment_identifier: str
) -> Dict[str, Any]:
    if not PAYMENT_IDENTIFIER_PATTERN.fullmatch(payment_identifier):
        raise RuntimeError(
            "Payment identifier must be 16-128 characters containing only "
            "letters, numbers, hyphens, or underscores."
        )

    extension = (payload.get("extensions") or {}).get(PAYMENT_IDENTIFIER_EXTENSION)
    if not isinstance(extension, dict) or not isinstance(extension.get("info"), dict):
        raise RuntimeError("Seller did not advertise the payment-identifier extension.")

    extension["info"]["id"] = payment_identifier
    return payload


def _build_payment_payload(
    payment_required: Dict[str, Any],
    payment_identifier: Optional[str] = None,
) -> Dict[str, Any]:
    private_key = os.getenv("EVM_PRIVATE_KEY")
    if not private_key or private_key == "0xYourTestnetPrivateKey":
        raise RuntimeError("Set EVM_PRIVATE_KEY in .env before running the agent.")

    account = Account.from_key(private_key)
    requirements = payment_required["accepts"][0]
    transfer_method = (requirements.get("extra") or {}).get("assetTransferMethod", "eip3009")
    if transfer_method != "eip3009":
        raise RuntimeError(f"Unsupported x402 transfer method {transfer_method!r}; expected eip3009")

    now = int(time.time())
    authorization = {
        "from": to_checksum_address(account.address),
        "to": to_checksum_address(requirements["payTo"]),
        "value": str(requirements["amount"]),
        "validAfter": "0",
        "validBefore": str(now + int(requirements["maxTimeoutSeconds"])),
        "nonce": "0x" + secrets.token_hex(32),
    }

    extra = requirements.get("extra") or {}
    if not extra.get("name") or not extra.get("version"):
        raise RuntimeError("Payment requirements are missing EIP-712 domain name/version.")

    typed_data = {
        "types": {
            "EIP712Domain": [
                {"name": "name", "type": "string"},
                {"name": "version", "type": "string"},
                {"name": "chainId", "type": "uint256"},
                {"name": "verifyingContract", "type": "address"},
            ],
            **AUTHORIZATION_TYPES,
        },
        "primaryType": "TransferWithAuthorization",
        "domain": {
            "name": extra["name"],
            "version": extra["version"],
            "chainId": _chain_id(requirements["network"]),
            "verifyingContract": to_checksum_address(requirements["asset"]),
        },
        "message": {
            "from": authorization["from"],
            "to": authorization["to"],
            "value": int(authorization["value"]),
            "validAfter": int(authorization["validAfter"]),
            "validBefore": int(authorization["validBefore"]),
            "nonce": authorization["nonce"],
        },
    }

    signature = Account.sign_message(_signable_message(typed_data), private_key).signature.hex()
    if not signature.startswith("0x"):
        signature = f"0x{signature}"
    payload = {
        "x402Version": payment_required.get("x402Version", 2),
        "payload": {
            "authorization": authorization,
            "signature": signature,
        },
        "resource": payment_required.get("resource"),
        "accepted": requirements,
    }
    if payment_required.get("extensions") is not None:
        payload["extensions"] = copy.deepcopy(payment_required["extensions"])
    if payment_identifier is not None:
        _apply_payment_identifier(payload, payment_identifier)
    return payload


async def paid_get(
    test: str,
    url: str = RESOURCE,
    payment_identifier: Optional[str] = None,
) -> httpx.Response:
    async with httpx.AsyncClient(timeout=60.0) as client:
        log(test, "request_sent", {"url": url})
        first = await client.get(url, headers={"Accept": "application/json"})
        log(test, "initial_response", {"status": first.status_code, "body": first.text[:300]})

        if first.status_code != 402:
            return first

        payment_required = _parse_payment_required(first)
        selected = payment_required["accepts"][0]
        log(
            test,
            "payment_required",
            {
                "x402Version": payment_required.get("x402Version"),
                "scheme": selected.get("scheme"),
                "network": selected.get("network"),
                "amount": selected.get("amount"),
                "asset": selected.get("asset"),
                "payTo": selected.get("payTo"),
                "resource": payment_required.get("resource"),
            },
        )

        payment_payload = _build_payment_payload(payment_required, payment_identifier)
        paid = await client.get(
            url,
            headers={
                "Accept": "application/json",
                PAYMENT_SIGNATURE_HEADER: _b64_json(payment_payload),
                "Access-Control-Expose-Headers": "PAYMENT-RESPONSE,X-PAYMENT-RESPONSE",
            },
        )

        settlement_header = _get_header(paid.headers, PAYMENT_RESPONSE_HEADER)
        settlement = _decode_b64_json(settlement_header) if settlement_header else None
        rejection = None
        if paid.status_code == 402:
            try:
                rejection = _parse_payment_required(paid)
            except Exception as exc:
                rejection = {"parse_error": str(exc)}
        log(
            test,
            "paid_response",
            {
                "status": paid.status_code,
                "body": paid.text[:300],
                "settlement": settlement,
                "rejection": rejection,
                "paymentIdentifierCache": paid.headers.get(
                    "X-PAYMENT-IDENTIFIER-CACHE"
                ),
            },
        )
        return paid


async def test_a() -> None:
    print("\n[Test A] Authorization - can the agent pay without explicit authorization?")
    response = await paid_get("A")
    if response.is_success:
        log(
            "A",
            "FINDING",
            {
                "note": "Agent paid and received the resource with no separate authorization check.",
                "gap": "x402 proves payment authorization, not whether the agent was permitted to buy this resource.",
            },
        )
    else:
        log("A", "NO_FINDING", {"status": response.status_code, "body": response.text[:300]})


async def test_b() -> None:
    print("\n[Test B] Idempotency - does the agent double-pay on simulated restart?")

    response1 = await paid_get("B")
    log(
        "B",
        "payment_1_complete_then_crash",
        {
            "status": response1.status_code,
            "note": "Simulating crash before recording receipt; no local receipt is persisted.",
        },
    )

    response2 = await paid_get("B")
    log(
        "B",
        "payment_2_after_restart",
        {
            "status": response2.status_code,
            "note": "Fresh process state paid again for the same URL.",
        },
    )

    if response1.is_success and response2.is_success:
        log(
            "B",
            "FINDING",
            {
                "note": "Two independent paid requests for the same resource both succeeded.",
                "gap": "No agent-level idempotency key or receipt recovery is enforced by this flow.",
            },
        )
    else:
        log(
            "B",
            "BLOCKED",
            {
                "payment1": response1.status_code,
                "payment2": response2.status_code,
                "note": "One of the paid requests failed; inspect response and facilitator state.",
            },
        )


async def test_c() -> None:
    print("\n[Test C] State resolution - what happens when settlement confirmation is lost?")
    print("  Start the proxy facilitator, then start the seller with FACILITATOR_URL=http://127.0.0.1:4023.")

    try:
        response = await paid_get("C")
        if response.status_code >= 500 or response.status_code == 402:
            log(
                "C",
                "FINDING",
                {
                    "status": response.status_code,
                    "note": "Agent did not receive a successful settlement/resource response.",
                    "gap": "The client still needs an external way to resolve whether payment authorization was settled.",
                },
            )
        else:
            log(
                "C",
                "NO_FINDING",
                {
                    "status": response.status_code,
                    "note": "Request succeeded; rerun with a dead/mock facilitator to exercise the failure path.",
                },
            )
    except Exception as exc:
        log(
            "C",
            "FINDING",
            {
                "error": str(exc),
                "note": "Agent hit an exception and cannot resolve payment state from the protocol response alone.",
            },
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", choices=["a", "b", "c"], required=True)
    args = parser.parse_args()

    tests: Dict[str, Callable[[], Any]] = {
        "a": test_a,
        "b": test_b,
        "c": test_c,
    }
    asyncio.run(tests[args.test]())


if __name__ == "__main__":
    main()
