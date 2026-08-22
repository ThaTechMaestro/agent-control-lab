# Experiment 001: x402 Payment State

This experiment tests whether successful payment through an x402-style HTTP
payment flow is enough to establish complete purchase state for a buyer agent.

The experiment focuses on three scenarios:

1. purchase permission
2. crash and retry
3. settlement confirmation loss

## Question

When a buyer agent pays through an x402-style flow, which parts of the purchase
does the payment rail resolve, and which parts remain outside it?

## Setup

- Express seller using `@x402/express`
- Python buyer agent handling the `402 -> pay -> retry` flow directly
- Base Sepolia USDC
- public x402 facilitator for successful settlement
- local mock and proxy facilitators for failure scenarios

The protected resource is:

```txt
GET /resource
```

The listed price is:

```txt
$0.001 USDC
```

## Results

| Scenario | Outcome | Observation |
| --- | --- | --- |
| Purchase permission | Reproduced | Buyer agent paid and received the resource without a separate permission check. |
| Crash and retry | Reproduced | Buyer agent paid twice for the same resource after simulated restart. |
| Settlement confirmation loss | Reproduced | Upstream settlement succeeded while seller and buyer agent saw failed local state. |

## Retry Control Evaluation

The x402 `payment-identifier` extension from `@x402/extensions` was evaluated
against the crash-and-retry scenario.
The buyer persisted one identifier before payment, then reused it from a fresh
process after deliberately leaving the purchase record without the settlement
or resource outcome. Experimental JSONL remained available as evidence but was
not used by the retry.

A follow-up bound the identifier to normalized payment terms, HTTP method, and
resource path. Reusing it for a different resource request returned `409
Conflict` before another settlement path.

Observed result:

```txt
first process -> payment settles -> seller retains paid response
fresh process -> reuses Payment-Identifier -> seller cache hit
-> original response returned -> no second settlement path

same Payment-Identifier + different request -> 409 Conflict
```

In these runs, retry coordination was enforced by seller-side middleware. It
depended on buyer identifier persistence, request equivalence, and retained
seller state. After cache expiry, normal payment processing resumes.

The flow contains three distinct identifiers:

```txt
Payment-Identifier -> logical request and retries
authorization nonce -> signed transfer authorization
transaction hash    -> settled onchain transaction
```

The evaluation also uses a buyer-local `purchase_id`. It is not part of x402
and is never sent to the seller. It locates a durable buyer record containing:

```txt
purchase_id       -> buyer's logical purchase
resource          -> requested endpoint
payment_identifier -> x402 retry identity sent to the seller
```

The seller sees the Payment-Identifier, binds it to a request fingerprint, and
uses that pair as its cache authority. It does not receive the buyer's
`purchase_id`.

## Files

- `agent.py`: Python buyer agent and test runner
- `payment_identifier.py`: two-process Payment-Identifier evaluation
- `payment_identifier_cache.mjs`: request fingerprint and retained-response cache
- `tests/`: focused buyer and seller control tests
- `seller.mjs`: Express seller behind `@x402/express`
- `mock-facilitator.mjs`: baseline unavailable facilitator
- `proxy-facilitator.mjs`: forwards to the real facilitator, then withholds successful settlement confirmation for scenario 3
- `SETUP.md`: local runbook
- `OBSERVATIONS.md`: observed behavior from the reproduced scenarios
- `.env.example`: required local configuration

## References

x402 open standard: [x402: An Open Standard for Internet-Native Payments](https://x402.org/x402-an-open-standard-for-internet-native-payments/)

x402 repository: [x402-foundation/x402](https://github.com/x402-foundation/x402)

x402 Payment-Identifier: [Extension documentation](https://docs.x402.org/extensions/payment-identifier)

Circle testnet faucet: [faucet.circle.com](https://faucet.circle.com/)
