# Observations

## Scenario 1: Purchase Permission

Observation: the buyer agent paid for `GET /resource` and received the protected
resource without a separate permission check beyond ability to pay.

Interpretation: the flow verified payment authorization and settlement. It did
not verify whether the buyer agent was permitted to make that purchase.

Observed pattern:

```txt
paid request without purchase permission
```

## Scenario 2: Crash and Retry

Observation: the buyer agent paid for the same `GET /resource` URL twice after
simulating a crash before local receipt persistence. Both attempts returned
success and settled independently.

Interpretation: without a stable purchase identity or receipt recovery path, a
fresh process can treat a retry as a new payable request.

Observed pattern:

```txt
crash retry becomes second payment
```

## Scenario 3: Settlement Confirmation Loss

Observation: the seller was pointed at a local proxy facilitator. The proxy
forwarded verification and settlement to the real x402 facilitator. Upstream
settlement succeeded, but the proxy returned `502` to the seller instead of
forwarding the successful settlement response.

Interpretation: upstream payment state can settle while the buyer agent and
seller remain in failed local state, with no delivered resource and no shared
resolution path in the response.

Observed pattern:

```txt
settled payment without delivery resolution
```

## Control Evaluation: x402 Payment-Identifier

Observation: the first buyer process persisted a Payment-Identifier, paid, and
left its purchase record without the settlement or resource outcome. A fresh
process reused the identifier without consulting the experimental JSONL. The
seller returned the retained paid response with the original transaction and
did not enter another settlement path.

Retry recovery evidence:

- purchase ID: `x402-id-live-20260822-001`
- Payment-Identifier: `pay_71f785adbb008eb6541575a3be884ba5`
- settlement transaction: [Base Sepolia transaction
  `0x37d5...0d3d71`](https://sepolia.basescan.org/tx/0x37d5b354aeae1e757767c0896a33d8d1d82103cae8c5f1892f6adbc6580d3d71)
- retry response: `200` with `X-PAYMENT-IDENTIFIER-CACHE: HIT`
- Base Sepolia receipt: one successful transfer of `1000` atomic USDC units

Interpretation: observed retry behavior required seller-advertised support,
buyer-held identity, and seller-side cache enforcement before another
settlement.

The local `purchase_id` and x402 Payment-Identifier are separate. The buyer
uses `purchase_id` to recover its durable record; only the Payment-Identifier is
sent through the extension and used by seller-side retry enforcement.

Additional request binding was evaluated separately. x402 Payment-Identifier
does not natively require this check; documentation warns buyers not to reuse an
identifier across logical requests. This harness bound identifier to request
details. After initial request settled, same Payment-Identifier was reused for
`/resource?variant=conflict`. Seller-side middleware returned `409 Conflict`
before another settlement path.

Request-binding evidence:

- purchase ID: `x402-binding-live-20260822-003`
- original settlement transaction: [Base Sepolia transaction
  `0x95b7...1db03`](https://sepolia.basescan.org/tx/0x95b76c8af006faa352145972109055ae35746053f703725b7263e758d071db03)
- conflicting response: `409`
- deterministic tests: equivalent request, material mismatch, cache hit,
  conflict, and expiry

Boundary: the guarantee lasts only while the seller retains authoritative cache
state. After expiry, the identifier is a cache miss and normal payment
processing resumes. Cache loss, concurrency, cross-instance coordination, and
failure before cache insertion were not tested.

## Summary

Successful payment did not establish complete purchase state in the baseline
flow. The buyer still needed purchase permission, retry identity, settlement
evidence, delivery state, and resolution after ambiguous failure.

Payment-Identifier changed the duplicate-payment outcome under a narrower set
of conditions: seller-advertised support, stable buyer-held identity, and
retained seller state. Request conflict rejection was an added harness control.
