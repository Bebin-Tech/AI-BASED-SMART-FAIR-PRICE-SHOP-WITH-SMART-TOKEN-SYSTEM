# Inventory, entitlements, and distribution

## Configure stock and entitlements

1. A government administrator opens Commodity catalog and adds the commodities the shops handle. The code and unit stay fixed so historical quantities remain comparable. Names can be updated in English and Tamil.
2. A shop administrator opens Inventory and configures the commodity and its low-stock threshold. Record a stock receipt with the received quantity and a reason. An adjustment accepts a positive or negative change with a reason. The backend rejects negative resulting stock and records successful changes in the stock ledger.
3. From Shop customers, choose Manage entitlements for a customer with a booking at the selected shop. Select a month, commodity, and allocated quantity. The monthly balance applies to the card across shops. An allocation can never be reduced below the quantity already distributed.

## Record distribution

Verify the customer's QR token, call the customer to the counter, then choose Record distribution in the live queue. The form shows the remaining entitlement and available stock for each commodity. Enter the quantities actually issued. Leaving a quantity blank skips that item. One or more positive quantities are required. A partially used entitlement remains available for a later token.

FastAPI verifies the serving entry and rechecks stock and entitlements at submission. The receipt, stock deductions, entitlement usage, stock ledger, and completion of the booking and queue entry commit in one PostgreSQL transaction. The same quantities submitted again return the original receipt. Different quantities on the same completed token are rejected. Finishing queue service without recording a distribution is available for customers who leave without collecting rations.

Customers can find receipts under Ration distributions. An assigned shop operator can open the receipt from the shop's distribution history. Print receipt opens the browser print dialog to print or save a PDF. Receipt lines retain the commodity names and unit from the time of distribution.

## API and schema

| Endpoint | Purpose |
| --- | --- |
| GET, POST /api/v1/catalog/commodities | List configured commodities or add one as a government administrator. |
| PUT /api/v1/catalog/commodities/{id} | Update commodity names as a government administrator. |
| GET /api/v1/shops/{shop_id}/inventory | Read on-hand quantities and threshold status. |
| PUT /api/v1/shops/{shop_id}/inventory/{commodity_id} | Configure an item at the shop and its threshold. |
| GET, POST /api/v1/shops/{shop_id}/stock-transactions | Read the shop ledger or record a stock update as an administrator. |
| GET, PUT /api/v1/shops/{shop_id}/customers/{customer_id}/allocations | Read and manage a scoped customer's monthly allocations as an administrator. |
| GET, POST /api/v1/shops/{shop_id}/queue/{entry_id}/distribution | Read eligible quantities or record an atomic distribution. |
| GET /api/v1/customer/distributions | List the signed-in customer's distribution receipts. |
| GET /api/v1/shops/{shop_id}/distributions | List receipts for the authorized shop. |
| GET /api/v1/distributions/{distribution_id}/receipt | Read a receipt as its owner or an authorized shop operator. |

Migration 0006_distribution adds shop inventory, immutable stock movements, distribution receipts, and distribution lines. One receipt per booking and one stock movement per receipt commodity are enforced by database constraints. A shop lock serializes stock and distribution updates. A card lock serializes writes to the shared entitlement. Stock update retries use the caller's request identifier. Decimal quantities support up to three fractional digits.

## Verify locally

Start the Compose stack, then run the backend suite and the frontend build. The following PowerShell session runs the real PostgreSQL checks and the Phase 8 browser test. The fixture uses temporary shops, stock, operators, and customer accounts.

```powershell
$run = node -e "console.log(require('node:crypto').randomBytes(6).toString('hex'))"
try {
    $env:FPS_E2E_DISTRIBUTION_FIXTURE = Get-Content -Raw backend/tests/postgres_distribution_smoke.py |
        docker compose exec -T api python - prepare $run
    if ($LASTEXITCODE -ne 0) { throw 'Distribution concurrency checks or fixture setup failed' }
    $env:FPS_E2E_BASE_URL = 'http://localhost:5173'
    npm.cmd --prefix frontend run test:e2e -- distribution.spec.js
    if ($LASTEXITCODE -ne 0) { throw 'Distribution browser test failed' }
}
finally {
    Remove-Item Env:FPS_E2E_DISTRIBUTION_FIXTURE, Env:FPS_E2E_BASE_URL -ErrorAction SilentlyContinue
    Get-Content -Raw backend/tests/postgres_distribution_smoke.py | docker compose exec -T api python - cleanup $run
}
```
