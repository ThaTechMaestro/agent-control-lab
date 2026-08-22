import "dotenv/config";

import express from "express";
import { HTTPFacilitatorClient } from "@x402/core/server";
import { ExactEvmScheme } from "@x402/evm/exact/server";
import {
  paymentMiddlewareFromHTTPServer,
  x402HTTPResourceServer,
  x402ResourceServer,
} from "@x402/express";
import {
  PAYMENT_IDENTIFIER,
  declarePaymentIdentifierExtension,
  extractPaymentIdentifier,
  paymentIdentifierResourceServerExtension,
} from "@x402/extensions/payment-identifier";

const app = express();

const SELLER_ADDRESS = process.env.SELLER_WALLET_ADDRESS;
const FACILITATOR_URL = process.env.FACILITATOR_URL || "https://x402.org/facilitator";
const PORT = Number(process.env.PORT || 4021);
const HOST = process.env.HOST || "127.0.0.1";
const NETWORK = process.env.X402_NETWORK || "eip155:84532";
const PAYMENT_IDENTIFIER_ENABLED = process.env.PAYMENT_IDENTIFIER_ENABLED === "true";
const PAYMENT_IDENTIFIER_CACHE_TTL_MS = Number(
  process.env.PAYMENT_IDENTIFIER_CACHE_TTL_MS || 300_000,
);

if (!SELLER_ADDRESS || SELLER_ADDRESS === "0xYourEvmAddress") {
  throw new Error("Set SELLER_WALLET_ADDRESS in .env before starting the seller.");
}

app.set("trust proxy", true);
app.use(express.json());

const facilitator = new HTTPFacilitatorClient({ url: FACILITATOR_URL });
const resourceServer = new x402ResourceServer(facilitator).register(
  NETWORK,
  new ExactEvmScheme(),
);

if (PAYMENT_IDENTIFIER_ENABLED) {
  resourceServer.registerExtension(paymentIdentifierResourceServerExtension);
}

// Experiment-only cache for the same-identifier, same-request path. It is not
// a production implementation: request fingerprints, concurrency, durability,
// and cross-instance coordination are intentionally outside this evaluation.
const paymentIdentifierCache = new Map();

function paymentIdentifierFromRequest(req) {
  const encodedPayload = req.get("PAYMENT-SIGNATURE") || req.get("X-PAYMENT");
  if (!encodedPayload) return null;

  try {
    const payload = JSON.parse(Buffer.from(encodedPayload, "base64").toString("utf8"));
    return extractPaymentIdentifier(payload);
  } catch {
    return null;
  }
}

function paymentIdentifierCacheMiddleware(req, res, next) {
  if (!PAYMENT_IDENTIFIER_ENABLED || req.method !== "GET" || req.path !== "/resource") {
    return next();
  }

  const paymentId = paymentIdentifierFromRequest(req);
  if (!paymentId) return next();

  const cached = paymentIdentifierCache.get(paymentId);
  if (cached && Date.now() - cached.cachedAt < PAYMENT_IDENTIFIER_CACHE_TTL_MS) {
    console.log(
      JSON.stringify({
        event: "payment_identifier_cache_hit",
        paymentIdentifier: paymentId,
      }),
    );
    res.status(cached.status);
    for (const [key, value] of Object.entries(cached.headers)) {
      res.setHeader(key, value);
    }
    res.setHeader("X-PAYMENT-IDENTIFIER-CACHE", "HIT");
    return res.end(cached.body);
  }

  if (cached) paymentIdentifierCache.delete(paymentId);

  const originalEnd = res.end.bind(res);
  res.end = function (chunk, encoding, callback) {
    if (res.statusCode === 200) {
      const headers = {};
      for (const [key, value] of Object.entries(res.getHeaders())) {
        if (value != null) headers[key] = String(value);
      }
      paymentIdentifierCache.set(paymentId, {
        status: res.statusCode,
        headers,
        body: chunk ? Buffer.from(chunk) : Buffer.alloc(0),
        cachedAt: Date.now(),
      });
      console.log(
        JSON.stringify({
          event: "payment_identifier_response_cached",
          paymentIdentifier: paymentId,
        }),
      );
    }
    return originalEnd(chunk, encoding, callback);
  };

  return next();
}

app.get("/health", (_req, res) => {
  res.json({
    ok: true,
    network: NETWORK,
    facilitator: FACILITATOR_URL,
    paymentIdentifierEnabled: PAYMENT_IDENTIFIER_ENABLED,
  });
});

app.use(paymentIdentifierCacheMiddleware);

const routes = {
  "GET /resource": {
    accepts: {
      scheme: "exact",
      price: "$0.001",
      network: NETWORK,
      payTo: SELLER_ADDRESS,
      maxTimeoutSeconds: 120,
    },
    description: "Experiment 001 - protected resource",
    ...(PAYMENT_IDENTIFIER_ENABLED
      ? {
          extensions: {
            [PAYMENT_IDENTIFIER]: declarePaymentIdentifierExtension(true),
          },
        }
      : {}),
  },
};

const httpServer = new x402HTTPResourceServer(resourceServer, routes);
app.use(paymentMiddlewareFromHTTPServer(httpServer));

app.get("/resource", (_req, res) => {
  res.json({
    data: "resource delivered",
    timestamp: Date.now() / 1000,
  });
});

app.listen(PORT, HOST, () => {
  console.log(
    JSON.stringify({
      event: "seller_started",
      host: HOST,
      port: PORT,
      network: NETWORK,
      facilitator: FACILITATOR_URL,
      paymentIdentifierEnabled: PAYMENT_IDENTIFIER_ENABLED,
      paymentIdentifierCacheTtlMs: PAYMENT_IDENTIFIER_ENABLED
        ? PAYMENT_IDENTIFIER_CACHE_TTL_MS
        : null,
    }),
  );
});
