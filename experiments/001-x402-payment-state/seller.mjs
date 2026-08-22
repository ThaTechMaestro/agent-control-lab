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
import {
  fingerprintPaymentRequest,
  PaymentIdentifierCache,
} from "./payment_identifier_cache.mjs";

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

const paymentIdentifierCache = new PaymentIdentifierCache({
  ttlMs: PAYMENT_IDENTIFIER_CACHE_TTL_MS,
});

function paymentIdentifierContextFromRequest(req) {
  const encodedPayload = req.get("PAYMENT-SIGNATURE") || req.get("X-PAYMENT");
  if (!encodedPayload) return null;

  try {
    const payload = JSON.parse(Buffer.from(encodedPayload, "base64").toString("utf8"));
    const paymentId = extractPaymentIdentifier(payload);
    if (!paymentId) return null;
    return {
      paymentId,
      fingerprint: fingerprintPaymentRequest({
        method: req.method,
        resource: req.originalUrl,
        paymentPayload: payload,
      }),
    };
  } catch {
    return null;
  }
}

function paymentIdentifierCacheMiddleware(req, res, next) {
  if (!PAYMENT_IDENTIFIER_ENABLED || req.method !== "GET" || req.path !== "/resource") {
    return next();
  }

  const context = paymentIdentifierContextFromRequest(req);
  if (!context) return next();

  const { paymentId, fingerprint } = context;
  const lookup = paymentIdentifierCache.lookup(paymentId, fingerprint);

  if (lookup.outcome === "conflict") {
    console.log(
      JSON.stringify({
        event: "payment_identifier_conflict",
        paymentIdentifier: paymentId,
      }),
    );
    return res.status(409).json({ error: "payment_identifier_conflict" });
  }

  if (lookup.outcome === "hit") {
    const cached = lookup.response;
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

  const originalEnd = res.end.bind(res);
  res.end = function (chunk, encoding, callback) {
    if (res.statusCode === 200) {
      const headers = {};
      for (const [key, value] of Object.entries(res.getHeaders())) {
        if (value != null) headers[key] = String(value);
      }
      paymentIdentifierCache.store(paymentId, fingerprint, {
        status: res.statusCode,
        headers,
        body: chunk ? Buffer.from(chunk) : Buffer.alloc(0),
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
