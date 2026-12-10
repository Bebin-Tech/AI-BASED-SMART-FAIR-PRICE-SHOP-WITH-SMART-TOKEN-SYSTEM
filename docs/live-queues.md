# Live shop queues

## Use the queue

Check a customer in through the shop's QR verification screen during the collection slot. A successful verification adds one waiting entry. Scanning the same valid token again returns its current status and leaves its position unchanged.

Customers open My bookings and select View queue. Their page shows their token, position among waiting customers, the current and next token numbers, and waiting, delayed, and finished-service counts. Waiting customers are ordered by check-in time. A customer who checked in during the slot can remain waiting after the slot ends and is marked delayed.

Shop admins and staff open Live queue and select an assigned shop if they have several. Call next moves the longest-waiting token to the counter. Each shop runs one counter per collection day in this phase. Finish queue service releases the counter and preserves the completed queue entry. Mark no show releases it after confirmation. A new service day has an independent queue, and outstanding entries from the previous day are closed by the background worker.

Select Record distribution to issue ration stock and complete the booking and queue entry together. Finish queue service releases the counter without issuing stock. In that case the booking returns to confirmed for the remainder of the slot, or expires if the slot has ended. See the [distribution guide](inventory-distribution.md).

## API and transport

| Endpoint | Purpose |
| --- | --- |
| GET /api/v1/customer/bookings/{token_id}/queue | Read a booking owner's queue summary, status, and position. |
| GET /api/v1/shops/{shop_id}/queue | Read an assigned shop's current-day waiting list. |
| POST /api/v1/shops/{shop_id}/queue/call-next | Move the first waiting token to an idle counter. |
| POST /api/v1/shops/{shop_id}/queue/{entry_id}/finish | Release the specified active entry with COMPLETED or NO_SHOW. |
| WS /api/v1/ws/queues/bookings/{token_id} | Subscribe to a customer queue. |
| WS /api/v1/ws/queues/shops/{shop_id} | Subscribe to the operator view. |

The WebSocket expects the access token in the first text frame and checks the session, shop assignment or booking ownership, and request origin. Configure the frontend origin in CORS_ORIGINS and forward WebSocket upgrades through the deployment proxy. Use WSS in deployed HTTPS environments. React reconnects automatically and uses read-only REST snapshots during interruptions.

Migration 0004_queue introduces one record per booking and a partial unique index for the serving entry for each shop and collection date. QR verification and staff actions lock the shop row before transitioning queue state. A repeated finish request identifies the specific entry, so it cannot clear a later customer. Each active shop/date stream uses a shared database reader in each API process, and clients receive changes to their view.

## Verify with a local Compose stack

Start the app and run the backend suite and frontend build. The live smoke script below checks concurrent QR verification, staff calls, and duplicate finish requests on PostgreSQL. The browser test opens independent staff and customer sessions and observes WebSocket updates without a reload. The commands provision and remove a disposable fixture.

```powershell
$run = node -e "console.log(require('node:crypto').randomBytes(6).toString('hex'))"
try {
    $env:FPS_E2E_QUEUE_FIXTURE = Get-Content -Raw backend/tests/postgres_queue_smoke.py | docker compose exec -T api python - prepare $run
    if ($LASTEXITCODE -ne 0) { throw 'Queue concurrency tests or fixture setup failed' }
    $env:FPS_E2E_BASE_URL = 'http://localhost:5173'
    npm.cmd --prefix frontend run test:e2e -- -g "live Phase 6"
    if ($LASTEXITCODE -ne 0) { throw 'Live queue browser test failed' }
}
finally {
    Remove-Item Env:FPS_E2E_QUEUE_FIXTURE, Env:FPS_E2E_BASE_URL -ErrorAction SilentlyContinue
    Get-Content -Raw backend/tests/postgres_queue_smoke.py | docker compose exec -T api python - cleanup $run
}
```
