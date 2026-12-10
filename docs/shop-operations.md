# Shop administration and staff operations

## Use the dashboards

Provision a shop and an assigned operator account using the [customer catalog](customer-portal.md) and [authentication setup](authentication.md) guides. Sign in with the Shop Admin or Shop Staff role. The shop selector lists active assigned shops and keeps the selection when you navigate between the dashboard, customer directory, bookings, QR check-in, and live queue.

Shop Admin has a daily booking summary, an assigned shop customer count, administrative contact details when available, and collection slot settings. Shop Staff sees a shorter arrivals summary and the same QR check-in and queue controls for assigned shops. Both dashboards use the same verification and queue APIs as the standalone QR and queue screens.

Open Shop customers to search by name or masked card ending. Shop Admin can also search by a contact value. The directory includes currently active customer accounts that have a booking history at the selected shop. A profile by itself does not establish a shop relationship. No full ration card number or card digest is returned.

Open Shop bookings for the selected shop's daily bookings. Use the collection date and status controls to filter the paginated view. A pending booking whose slot has ended is reported as expired even before the background expiry job updates the stored record. Customer names in the operational views are shown when the customer has saved a profile.

## Access and APIs

| Endpoint | Purpose |
| --- | --- |
| GET /api/v1/operator/shops | List active assigned shops for a shop admin or staff member. |
| GET /api/v1/shops/{shop_id}/dashboard | Read the shop summary for the current day or a supplied date. |
| GET /api/v1/shops/{shop_id}/customers | Paginated directory scoped to shop booking history. Supports q, limit, and offset. |
| GET /api/v1/shops/{shop_id}/bookings | Paginated booking history scoped by shop. Supports date, status, limit, and offset. |

FastAPI checks the operator's current assignment on each shop route. Government administrators can read these views for active shops through the API. Shop staff responses omit the contact fields, and staff searches do not match on contact data. Slot changes remain restricted to shop and government administrators. Queue and check-in mutations use the existing authorization and concurrency rules. Migration 0005_shop_operations adds an index for shop and customer booking activity.

## Verify in the local Compose stack

Run the backend suite and frontend build. The PostgreSQL smoke test checks cross-shop denial, staff contact filtering, and staff restrictions on slot configuration. It prepares short-lived browser fixtures for comparing the dashboards, switching shops, and verifying a backend-generated QR image before calling the next customer.

```powershell
$run = node -e "console.log(require('node:crypto').randomBytes(6).toString('hex'))"
try {
    $env:FPS_E2E_OPERATIONS_FIXTURE = Get-Content -Raw backend/tests/postgres_operations_smoke.py |
        docker compose exec -T api python - prepare $run
    if ($LASTEXITCODE -ne 0) { throw 'Shop access checks or fixture setup failed' }
    $env:FPS_E2E_BASE_URL = 'http://localhost:5173'
    npm.cmd --prefix frontend run test:e2e -- operations.spec.js
    if ($LASTEXITCODE -ne 0) { throw 'Shop operations browser tests failed' }
}
finally {
    Remove-Item Env:FPS_E2E_OPERATIONS_FIXTURE, Env:FPS_E2E_BASE_URL -ErrorAction SilentlyContinue
    Get-Content -Raw backend/tests/postgres_operations_smoke.py | docker compose exec -T api python - cleanup $run
}
```
