import assert from "node:assert/strict";
import test from "node:test";

import {
  fingerprintPaymentRequest,
  PaymentIdentifierCache,
} from "../payment_identifier_cache.mjs";

function request(overrides = {}) {
  return {
    method: "GET",
    resource: "/resource?b=2&a=1",
    paymentPayload: {
      accepted: {
        scheme: "exact",
        network: "eip155:84532",
        asset: "0x036CbD53842c5426634e7929541eC2318f3dCF7e",
        amount: "1000",
        payTo: "0xCb90377832DA48f953b7Ea49a31b4439A01dcd44",
        ...overrides,
      },
    },
  };
}

test("equivalent requests produce the same fingerprint", () => {
  const first = fingerprintPaymentRequest(request());
  const second = fingerprintPaymentRequest({
    ...request(),
    resource: "/resource?a=1&b=2",
  });

  assert.equal(first, second);
});

test("material payment changes produce a different fingerprint", () => {
  const original = fingerprintPaymentRequest(request());

  for (const [field, value] of [
    ["scheme", "upto"],
    ["network", "eip155:1"],
    ["asset", "0x1111111111111111111111111111111111111111"],
    ["amount", "2000"],
    ["payTo", "0x2222222222222222222222222222222222222222"],
  ]) {
    assert.notEqual(original, fingerprintPaymentRequest(request({ [field]: value })));
  }

  assert.notEqual(
    original,
    fingerprintPaymentRequest({ ...request(), resource: "/another-resource" }),
  );
  assert.notEqual(original, fingerprintPaymentRequest({ ...request(), method: "POST" }));
});

test("same identifier and fingerprint returns the retained response", () => {
  const cache = new PaymentIdentifierCache({ ttlMs: 1_000, now: () => 100 });
  cache.store("pay_123", "fingerprint-a", { status: 200 });

  assert.deepEqual(cache.lookup("pay_123", "fingerprint-a"), {
    outcome: "hit",
    response: { status: 200 },
  });
});

test("same identifier and different fingerprint returns conflict", () => {
  const cache = new PaymentIdentifierCache({ ttlMs: 1_000, now: () => 100 });
  cache.store("pay_123", "fingerprint-a", { status: 200 });

  assert.deepEqual(cache.lookup("pay_123", "fingerprint-b"), {
    outcome: "conflict",
  });
});

test("expired identifier returns a cache miss", () => {
  let now = 100;
  const cache = new PaymentIdentifierCache({ ttlMs: 1_000, now: () => now });
  cache.store("pay_123", "fingerprint-a", { status: 200 });
  now = 1_100;

  assert.deepEqual(cache.lookup("pay_123", "fingerprint-a"), {
    outcome: "miss",
  });
});
