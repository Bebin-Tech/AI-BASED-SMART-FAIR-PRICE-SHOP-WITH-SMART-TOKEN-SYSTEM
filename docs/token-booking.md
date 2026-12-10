# Token booking and verification

## Set up a shop's schedule

Set a distinct TOKEN_QR_KEY with at least 32 random bytes on FastAPI. Use the same key across replicas. Changing it invalidates previously downloaded images. Customers with active bookings can download replacement images.

Provision a shop and a shop administrator using the catalog and account setup instructions. From the Shop Admin portal, open Manage slots, choose a date, set the shop's daily limit, and add a start time, end time, and capacity. Times use India Standard Time. The government role can configure a shop through the same API. Slot windows at the same shop cannot overlap.

## Book, reschedule, and check in

An authenticated customer with a registered ration card can reserve one active booking across all shops. From Find ration shops, open a shop and select Book collection slot. The booking window covers today through 30 calendar days ahead. A slot stops accepting bookings when it starts. The booking screen displays the smaller of the remaining slot places and the remaining daily allocations.

My bookings shows the collection time, status, and unique shop/day token number. Download QR token saves a PNG. Before the original slot starts, a booked token can be cancelled or rescheduled to another available slot at the same shop. Cancellation releases capacity. Rescheduling preserves the original record, assigns a new daily token number, and invalidates the previous QR. A failed replacement leaves the original booking intact.

At the assigned shop, staff or a shop administrator opens Verify QR token and selects the customer's PNG or JPEG QR image. The browser decodes the image and submits its signed payload. FastAPI checks the signature and expiry, the persisted booking, the caller's shop assignment, and the collection window before marking a token confirmed. Repeated verification returns the original confirmation during the slot. No ration distribution is recorded at check-in.

The QR expires at the end of the slot. The service rejects expired tokens immediately and records expiry in the database through a background sweep or the customer's booking history and booking actions. The QR contains the opaque token ID, expiry, and issuer/audience metadata.

## API

| Endpoint | Purpose |
| --- | --- |
| GET /api/v1/customer/shops/{shop_id}/slots?date=YYYY-MM-DD | List slots and available places for a shop and date. |
| GET, POST /api/v1/customer/bookings | List owned booking history or reserve a slot. |
| GET /api/v1/customer/bookings/{id} | Read an owned booking. |
| POST /api/v1/customer/bookings/{id}/cancel | Cancel an owned, eligible booking. |
| POST /api/v1/customer/bookings/{id}/reschedule | Reserve a replacement for an owned, eligible booking. |
| GET /api/v1/customer/bookings/{id}/qr | Download the active booking's PNG. |
| GET, POST /api/v1/shops/{shop_id}/booking-slots | Read shop slots or create a slot as an administrator. |
| PUT /api/v1/shops/{shop_id}/booking-limit | Configure the daily booking limit as an administrator. |
| POST /api/v1/shops/{shop_id}/tokens/verify | Verify and confirm an eligible token as an authorized shop operator. |

Migration 0003_booking adds booking slots, token bookings, and the shop daily limit. PostgreSQL row locks serialize competing reservations within a shop and booking changes for a customer. A partial unique index protects the customer's active booking, and a composite unique constraint protects shop/day numbers. The replacement operation changes the previous status and writes the new booking in the same transaction.

## Run the live booking tests

Start the development stack with Compose. From the project root, use this PowerShell command. The smoke script checks races for duplicate bookings, slot capacity, and the shop's daily limit. The browser suite then checks customer actions, the admin slot editor, and backend QR verification. The script removes its temporary rows when testing finishes.

```powershell
$run = node -e "console.log(require('node:crypto').randomBytes(6).toString('hex'))"
try {
    $fixture = Get-Content -Raw backend/tests/postgres_booking_smoke.py | docker compose exec -T api python - prepare $run
    if ($LASTEXITCODE -ne 0) { throw 'Booking smoke test setup failed' }
    $env:FPS_E2E_BOOKING_FIXTURE = $fixture
    $env:FPS_E2E_BASE_URL = 'http://localhost:5173'
    npm.cmd --prefix frontend run test:e2e -- -g "Phase 5"
    if ($LASTEXITCODE -ne 0) { throw 'Booking browser tests failed' }
}
finally {
    Remove-Item Env:FPS_E2E_BOOKING_FIXTURE, Env:FPS_E2E_BASE_URL -ErrorAction SilentlyContinue
    Get-Content -Raw backend/tests/postgres_booking_smoke.py | docker compose exec -T api python - cleanup $run
}
```
