import { createHash } from "node:crypto";

// Additional harness control: x402 Payment-Identifier does not require request
// fingerprint comparison or conflict rejection.

function requiredString(value, field) {
  if (value === undefined || value === null || value === "") {
    throw new TypeError(`Payment payload is missing ${field}.`);
  }
  return String(value);
}

function normalizeResourcePath(resource) {
  const url = new URL(resource, "http://local.invalid");
  const query = [...url.searchParams.entries()].sort(([aKey, aValue], [bKey, bValue]) =>
    aKey === bKey ? aValue.localeCompare(bValue) : aKey.localeCompare(bKey),
  );
  const search = new URLSearchParams(query).toString();
  return search ? `${url.pathname}?${search}` : url.pathname;
}

export function fingerprintPaymentRequest({ method, resource, paymentPayload }) {
  const accepted = paymentPayload?.accepted;
  if (!accepted) throw new TypeError("Payment payload is missing accepted requirements.");

  const normalized = {
    scheme: requiredString(accepted.scheme, "accepted.scheme").toLowerCase(),
    network: requiredString(accepted.network, "accepted.network").toLowerCase(),
    asset: requiredString(accepted.asset, "accepted.asset").toLowerCase(),
    amount: requiredString(accepted.amount, "accepted.amount"),
    payTo: requiredString(accepted.payTo, "accepted.payTo").toLowerCase(),
    method: requiredString(method, "HTTP method").toUpperCase(),
    resource: normalizeResourcePath(requiredString(resource, "resource path")),
  };

  return createHash("sha256").update(JSON.stringify(normalized)).digest("hex");
}

export class PaymentIdentifierCache {
  constructor({ ttlMs, now = Date.now }) {
    if (!Number.isFinite(ttlMs) || ttlMs <= 0) {
      throw new TypeError("Payment-Identifier cache TTL must be positive.");
    }
    this.ttlMs = ttlMs;
    this.now = now;
    this.entries = new Map();
  }

  lookup(paymentId, fingerprint) {
    const entry = this.entries.get(paymentId);
    if (!entry) return { outcome: "miss" };

    if (this.now() - entry.cachedAt >= this.ttlMs) {
      this.entries.delete(paymentId);
      return { outcome: "miss" };
    }

    if (entry.fingerprint !== fingerprint) {
      return { outcome: "conflict" };
    }

    return { outcome: "hit", response: entry.response };
  }

  store(paymentId, fingerprint, response) {
    this.entries.set(paymentId, {
      fingerprint,
      response,
      cachedAt: this.now(),
    });
  }
}
