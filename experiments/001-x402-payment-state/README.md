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
against the crash-and-retry scenario. Seller advertised the extension as
required in its `402` response. Buyer persisted one identifier before payment,
then reused it from a fresh process without a recorded settlement or resource
outcome.

Payment-Identifier itself caches by identifier and places identifier-reuse
discipline on buyer. This harness separately adds seller-side request binding:
identifier is bound to normalized payment terms, HTTP method, and request URL.
Conflicting reuse returns `409 Conflict` before another settlement path.

Observed result:

```txt
first process -> payment settles -> seller retains paid response
fresh process -> reuses Payment-Identifier -> seller cache hit
-> original response returned -> no second settlement path

added harness control:
same Payment-Identifier + changed request details -> 409 Conflict
```

In these runs, retry handling began with seller advertisement and depended on
buyer identifier persistence plus retained seller state. After cache expiry,
normal payment processing resumes.

| Identifier | Owner | Purpose |
| --- | --- | --- |
| `purchase_id` | Buyer only | Locates the buyer's logical purchase record; never sent to the seller. |
| Payment-Identifier | Buyer and seller | Connects retries to one paid request. |
| Authorization nonce | Payment rail | Identifies one signed transfer authorization. |
| Transaction hash | Chain | Identifies one settled transaction. |

Request fingerprinting and conflict rejection are added by this harness; they
are not native Payment-Identifier guarantees.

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
