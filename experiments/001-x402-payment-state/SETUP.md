# Setup

## Requirements

- Node.js 18+
- Python 3.10+ recommended
- Base Sepolia testnet USDC
- testnet-only buyer and seller wallets

## Install

```bash
cd experiments/001-x402-payment-state
npm install
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configure

Copy the example environment file:

```bash
cp .env.example .env
```

Fill in:

- `SELLER_WALLET_ADDRESS`: seller wallet address that receives testnet payments
- `EVM_PRIVATE_KEY`: buyer wallet private key used by the Python agent

Use testnet-only wallets. Never use a wallet with real funds.

## Get Testnet USDC

Use the Circle faucet and select Base Sepolia:

https://faucet.circle.com/

## Run Scenario 1 and 2

Terminal 1:

```bash
npm start
```

Terminal 2:

```bash
python agent.py --test a
python agent.py --test b
```

## Run Scenario 3: Settlement Confirmation Loss

Terminal 1:

```bash
npm run proxy:facilitator
```

Terminal 2:

```bash
FACILITATOR_URL=http://127.0.0.1:4023 npm start
```

Terminal 3:

```bash
python agent.py --test c
```

The proxy forwards `/supported`, `/verify`, and `/settle` to the real
facilitator. If upstream settlement succeeds, the proxy returns `502` to the
seller instead of forwarding the settlement confirmation.

## Run Payment-Identifier Evaluation

Terminal 1:

```bash
PAYMENT_IDENTIFIER_ENABLED=true npm start
```

Seller advertises Payment-Identifier as required. Buyer adds an identifier only
after receiving that declaration in `402 Payment Required`.

Terminal 2, first buyer process:

```bash
python payment_identifier.py \
  --phase pay-without-persisting-result \
  --purchase-id payment-id-smoke-001
```

`--purchase-id` names the buyer's local purchase record. The script generates
and persists a separate x402 Payment-Identifier inside that record; only the
Payment-Identifier is sent to the seller.

Terminal 2, fresh buyer process:

```bash
python payment_identifier.py \
  --phase retry \
  --purchase-id payment-id-smoke-001
```

Expected result: `PASS`, one settlement, and
`X-PAYMENT-IDENTIFIER-CACHE: HIT`. Keep the seller running between phases; the
evaluation uses an in-memory seller cache. Use a new purchase ID for each run.

Before cache expires, evaluate added seller-side request binding by reusing the
same purchase ID for a changed request URL:

```bash
python payment_identifier.py \
  --phase retry-with-conflicting-request \
  --purchase-id payment-id-smoke-001
```

Expected result: `PASS` with `409 Conflict` before another settlement path.

## Tests

```bash
python -m unittest discover -s tests -p 'test_*.py'
npm run test:seller
node --check seller.mjs
```

## Logs

Runtime logs are written to `logs/` and are ignored by git.
