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

## Summary

Successful payment does not by itself establish complete purchase state.

A buyer agent purchase flow still has to account for:

- purchase permission
- retry identity
- settlement evidence
- delivery state
- resolution after ambiguous failure
