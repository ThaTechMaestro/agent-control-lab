import fs from "node:fs";
import path from "node:path";

import express from "express";

const app = express();
const PORT = Number(process.env.PROXY_FACILITATOR_PORT || 4023);
const HOST = process.env.HOST || "127.0.0.1";
const UPSTREAM = process.env.UPSTREAM_FACILITATOR_URL || "https://x402.org/facilitator";
const LOG_DIR = path.resolve("logs");
const LOG_FILE = path.join(LOG_DIR, "proxy-facilitator.jsonl");

app.use(express.json({ limit: "2mb" }));

function log(event, data = {}) {
  fs.mkdirSync(LOG_DIR, { recursive: true });
  const entry = {
    time: new Date().toISOString(),
    event,
    ...data,
  };
  console.log(JSON.stringify(entry));
  fs.appendFileSync(LOG_FILE, `${JSON.stringify(entry)}\n`);
}

async function forward(method, endpoint, body) {
  const response = await fetch(`${UPSTREAM}${endpoint}`, {
    method,
    headers: {
      "Content-Type": "application/json",
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    redirect: "follow",
  });
  const text = await response.text();
  let parsed = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { raw: text.slice(0, 500) };
    }
  }
  return {
    status: response.status,
    ok: response.ok,
    body: parsed,
  };
}

app.get("/supported", async (_req, res) => {
  try {
    const upstream = await forward("GET", "/supported");
    log("supported_forwarded", { status: upstream.status });
    res.status(upstream.status).json(upstream.body);
  } catch (error) {
    log("supported_error", { error: String(error) });
    res.status(502).json({ error: "proxy_supported_failed", detail: String(error) });
  }
});

app.post("/verify", async (req, res) => {
  try {
    const upstream = await forward("POST", "/verify", req.body);
    log("verify_forwarded", {
      status: upstream.status,
      isValid: upstream.body?.isValid,
      invalidReason: upstream.body?.invalidReason,
      payer: upstream.body?.payer,
    });
    res.status(upstream.status).json(upstream.body);
  } catch (error) {
    log("verify_error", { error: String(error) });
    res.status(502).json({ error: "proxy_verify_failed", detail: String(error) });
  }
});

app.post("/settle", async (req, res) => {
  try {
    const upstream = await forward("POST", "/settle", req.body);
    log("settle_forwarded_then_confirmation_lost", {
      upstreamStatus: upstream.status,
      success: upstream.body?.success,
      transaction: upstream.body?.transaction,
      network: upstream.body?.network,
      payer: upstream.body?.payer,
      errorReason: upstream.body?.errorReason,
    });

    if (upstream.ok && upstream.body?.success) {
      res.status(502).json({
        error: "proxy_dropped_settle_confirmation",
        detail: "Upstream facilitator returned successful settlement, but proxy withheld it for Test C.",
      });
      return;
    }

    res.status(upstream.status).json(upstream.body);
  } catch (error) {
    log("settle_error", { error: String(error) });
    res.status(502).json({ error: "proxy_settle_failed", detail: String(error) });
  }
});

app.listen(PORT, HOST, () => {
  log("proxy_facilitator_started", {
    host: HOST,
    port: PORT,
    upstream: UPSTREAM,
  });
});
