# Phase 11 service notifications and complaints

## Portal workflows

- The inbox is available to all four roles. It shows unread counts, individual and bulk read controls, timestamps in India Standard Time, and links to the related record. The header checks for unread activity every 30 seconds.
- Customers receive in-app updates for token booking, rescheduling, cancellation, QR confirmation, approaching service, calls to the counter, completed distributions, and complaint responses.
- Customers can submit a categorized complaint against an active shop without a ration card or booking. The complaint detail page shows its current status and dated responses.
- Shop admins manage complaints for active assigned shops. Government admins can manage complaints across shops. Shop staff have no complaint management access.
- Administrators post a customer-visible response with each status update. The lifecycle supports Open, In review, Resolved, and Closed. Administrators can return a resolved complaint to review before closing it. Closed complaints are read-only.

The React portals use shared panels, buttons, headings, status badges and feedback styles. The public entry and the four role layouts use a common visual system, with a compact service menu on mobile and English/Tamil interface text.

## Database and background behavior

Run the Alembic migration through revision `0009_engagement` before starting the API. Docker Compose applies the migration at startup.

`notifications` indexes the recipient and creation timestamp for inbox queries and the recipient and read timestamp for unread counts. The recipient, event type and event ID uniquely identify a notification. Booking, queue and distribution events write to the inbox in the same transaction as their state changes.

The API worker checks once a minute for booked slots starting within the next 60 minutes. PostgreSQL row locking, a post-lock existence check and the uniqueness constraint prevent multiple workers from sending the same reminder. Cancelled, rescheduled-away and past slots are excluded by the active booking and time filters. An API outage can delay a reminder while its collection slot is still in the future.

`complaints` references the customer and shop. `complaint_responses` records the administrator, status and response text. Complaint details and notification reads are scoped in FastAPI and return with caching disabled. Responses, status changes, audit entries and customer notifications commit together.

Delivery is in-app. Firebase push, supporting-image uploads, individual complaint assignment and complaint report exports remain pending.

## Verification

From `backend`, run `python -m pytest -q` and `alembic check` against the migrated development database. From `frontend`, run `npm run build` and `npm run test:e2e`. Playwright uses a local Vite server by default. The optional live Phase 11 test uses disposable PostgreSQL fixtures created and removed by `backend/tests/postgres_engagement_smoke.py`. Pass the fixture JSON through `FPS_E2E_ENGAGEMENT_FIXTURE`. Keep its generated credentials out of logs and source control.

Endpoint schemas are available from FastAPI OpenAPI at `/docs` on the backend service.
