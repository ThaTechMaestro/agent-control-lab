import "dotenv/config";

import express from "express";
import { HTTPFacilitatorClient } from "@x402/core/server";
import { ExactEvmScheme } from "@x402/evm/exact/server";
import { paymentMiddleware, x402ResourceServer } from "@x402/express";

const app = express();

const SELLER_ADDRESS = process.env.SELLER_WALLET_ADDRESS;
const FACILITATOR_URL = process.env.FACILITATOR_URL || "https://x402.org/facilitator";
const PORT = Number(process.env.PORT || 4021);
const HOST = process.env.HOST || "127.0.0.1";
const NETWORK = process.env.X402_NETWORK || "eip155:84532";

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

app.get("/health", (_req, res) => {
  res.json({
    ok: true,
    network: NETWORK,
    facilitator: FACILITATOR_URL,
  });
});

app.use(
  paymentMiddleware(
    {
      "GET /resource": {
        accepts: {
          scheme: "exact",
          price: "$0.001",
          network: NETWORK,
          payTo: SELLER_ADDRESS,
          maxTimeoutSeconds: 120,
        },
        description: "Experiment 001 - protected resource",
      },
    },
    resourceServer,
  ),
);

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
    }),
  );
});
