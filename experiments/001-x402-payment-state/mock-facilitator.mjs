import express from "express";

const app = express();
const PORT = Number(process.env.MOCK_FACILITATOR_PORT || 4022);
const HOST = process.env.HOST || "127.0.0.1";

app.use(express.json({ limit: "1mb" }));

app.get("/supported", (_req, res) => {
  res.json({
    kinds: [
      {
        x402Version: 2,
        scheme: "exact",
        network: "eip155:84532",
      },
    ],
    extensions: [],
    signers: {},
  });
});

app.post("/verify", (_req, res) => {
  res.status(503).json({
    isValid: false,
    invalidReason: "mock_facilitator_unavailable",
    invalidMessage: "Mock facilitator is intentionally unavailable for Test C.",
  });
});

app.post("/settle", (_req, res) => {
  res.status(503).json({
    success: false,
    errorReason: "mock_facilitator_unavailable",
    errorMessage: "Mock facilitator is intentionally unavailable for Test C.",
    transaction: "",
    network: "eip155:84532",
  });
});

app.listen(PORT, HOST, () => {
  console.log(
    JSON.stringify({
      event: "mock_facilitator_started",
      host: HOST,
      port: PORT,
    }),
  );
});
