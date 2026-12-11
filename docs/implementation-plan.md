# Implementation plan

## Architecture

React owns navigation and presentation. Axios calls versioned FastAPI endpoints through a same-origin proxy. FastAPI owns authorization, application rules, and SQLAlchemy access to PostgreSQL. PostgreSQL is the selected transactional store. The API is the storage-independent client contract. Firebase Authentication can supply verified phone identities, Firebase Storage can hold private complaint documents, and FCM can deliver push notifications after those services are configured. Each Firebase integration will be mediated by backend authorization. Firestore would require a separate repository and transaction implementation if selected later.

Add API routers, Pydantic schemas, domain services, repositories, and SQLAlchemy models as each phase introduces them. Keep configuration and engine construction centralized. Store machine-learning training code and evaluation artifacts separately from request handlers.

## Data model for the next phases

| Tables | Relationships and integrity |
| --- | --- |
| users, customer_profiles, ration_cards | Unique login identity, one profile per customer, and protected card details with ownership controls. |
| districts, ration_shops, shop_staff | District-to-shop and user-to-shop relationships. Enforce shop scope on every staff operation. Deactivate shops without erasing history. |
| commodities, stock_inventory, stock_transactions, monthly_entitlements | Inventory keyed by shop and commodity. Use fixed precision quantities and retain an immutable stock ledger. Validate distribution against stock and the card's entitlement period. |
| token_bookings, queue_records, distribution_transactions | Unique daily shop token numbers, constrained active bookings, and one completed distribution per token. Lock capacity and stock rows in transactions. |
| notifications, complaints, ai_prediction_records, audit_logs, system_settings | Index owner and shop scope. Retain delivery and status history. Record model version and data provenance alongside predictions. Protect audit records with restricted write and read paths. |

Use generated primary keys, foreign keys, and UTC timestamps. Index shop/date/status for queue reads, card/period for entitlement reads, and shop/commodity/date for ledger reports. Introduce migrations in Phase 2. Restrict personal data to the customer and authorized shop or government roles. Use the shop timezone for booking windows and reporting dates.

## Phase sequence

| Phase | Delivery and verification |
| --- | --- |
| 1 | React, FastAPI, environment configuration, PostgreSQL connection, and service smoke checks. |
| 2 | Migrations, user and tenant schema, password and phone identity flows, JWT refresh and role authorization. Test role and shop isolation. |
| 3 | App shells, routing guards, responsive navigation, English and Tamil localization. Test navigation and viewport behavior. |
| 4 | Customer profile, ration cards, entitlement reads, and searchable shop discovery. Test ownership and query filters. |
| 5 | Slots, transactional capacity, signed QR verification, token history, cancellation, rescheduling, and expiry. Test concurrent capacity and token lifecycle. |
| 6 | Shop-scoped live queues, counter assignment, and reconnect handling. Test concurrent staff actions and live updates. |
| 7 | Shop admin and staff workflows. Test permissions and shop isolation through the UI and API. |
| 8 | Commodity, entitlement, inventory, and atomic distribution operations. Test stock balance, idempotency, and receipts. |
| 9 | Collect wait and service records, train and persist a regression model, and provide a fallback estimate. Report MAE, RMSE, R², and training data provenance. |
| 10 | Forecast commodity demand using distribution history. Validate forecasts using time-ordered evaluation and surface shortages. |
| 11 | In-app notifications, optional FCM, private complaint uploads, and complaint tracking. Test retries, attachment access, and status delivery. |
| 12 | Government analytics with server filters and PDF/CSV exports. Reconcile reports against ledger and booking records. |
| 13 | Harden rate limits, secrets, logging, data access, background workers, and indexes. Run defensive checks and document measured limits. |
| 14 | Run end-to-end, concurrency, accessibility, security, and load checks. Resolve critical and high-priority issues before approval for deployment. |

At each phase boundary, record the checks run and their results, update setup and API documentation, then commit the phase when repository write access is available. Push after a GitHub remote is configured.

## Development progress

Phase 1 established the React and FastAPI projects, the Compose stack, and the PostgreSQL readiness check. The three health and CORS tests and the React build passed. Local smoke checks loaded the React HTML and served module and confirmed that both the direct API and Vite-proxied API could query PostgreSQL.

Phase 2 added the first Alembic migration, email/password accounts, session refresh and revocation, Firebase phone identity exchange, government administrator provisioning, and shop-scoped authorization. All 11 backend tests passed. Alembic reported that the PostgreSQL schema matched the models. A disposable account passed registration, refresh, account lookup, shop access denial, and logout through the Vite proxy.

Phase 3 added React sign-in and registration, protected portals for all four roles, and persistent English and Tamil navigation. Real browser tests verified sign-in, reload, and logout for each role against FastAPI and PostgreSQL. The live suite caught a token refresh bug, which was fixed by reading the PostgreSQL return values by name. The optional OTP interface passed a simulated provider test. Live SMS verification requires a configured Firebase project and an authorized frontend domain.

Phase 4 added customer-owned profiles, masked ration-card registration, shop discovery by district or search term, and current-month entitlement balances. The PostgreSQL migration matches the application models. The 16 backend tests and 10 browser tests passed, including a live customer flow with PostgreSQL records. Four optional live role tests from Phase 3 were skipped in this run. The entitlement screen reads stored allocations and shows an empty state until an allocation exists.

Phase 5 added administrator-managed slots and limits, customer booking, cancellation and rescheduling, signed downloadable QR images, staff verification, and expiry. All 20 backend tests passed. The React build and PostgreSQL migration check passed. Thirteen browser tests passed, including live slot management, customer booking changes, and verification of a backend-generated QR image. Five optional integration tests from earlier phases were skipped in this run. The PostgreSQL race tests verified duplicate prevention and both slot and daily capacity enforcement.

Phase 6 added check-in queues, live customer position and serving updates, and staff controls to call the next token, finish queue service, or mark a no show. The queue operates independently for each shop and service day, with one serving counter per shop. Twenty-three backend tests and fifteen browser tests passed. The PostgreSQL race checks confirmed single check-in, a single successful concurrent call-next, and safe retries when finishing service. A two-session browser test verified updates without reloading. Five optional live tests from earlier phases were skipped.

Phase 7 added separate Shop Admin and Shop Staff dashboards, retained shop selection across operational screens, and introduced shop-scoped customer and booking views. QR check-in and queue actions run directly from both dashboards. Staff receive a reduced customer view, and authorization checks cover shop assignment, customer contact visibility and search, booking filters, and administrative slot changes. Twenty-six backend tests and eighteen browser tests passed. PostgreSQL checks exercised real shop assignments and operational APIs. Five optional live tests from earlier phases were skipped.

Phase 8 added the commodity catalog, per-shop stock and low-stock levels, stock movements, monthly entitlement administration, and atomic ration distribution. Each receipt retains the commodity details recorded at distribution time. Twenty-nine backend tests and thirteen browser tests passed. PostgreSQL concurrency checks verified stock consistency, rollback of a rejected distribution, and one receipt for simultaneous submissions. A live browser test covered the shop inventory, allocation, customer entitlement balance, and printable receipt. Eleven optional live tests from previous phases were skipped.

Phase 9 added live queue estimates, feature capture at check-in, a scikit-learn regression pipeline, saved models, validation metrics, and threshold-based retraining. The customer interface labels the prediction source and the government interface shows validation results. Thirty-two backend tests and fifteen browser tests passed, including a live estimate using a disposable PostgreSQL queue. The labelled simulation measured model MAE of 3.46 minutes and baseline MAE of 2.60 minutes on 300 held-out rows. The operational stack uses the queue calculation while recorded training data accumulates. Twelve optional earlier-phase integration tests were skipped.

Phase 10 added shop-level stock forecasting from recorded receipt history, shortage and replenishment calculations, monthly inventory utilization, and CSV export. The forecast selects a trend model only when it beats the recent-month baseline in rolling validation. Thirty-six backend tests and seventeen browser tests passed, including live PostgreSQL input history, stock report export, and administrator access checks. Thirteen optional live tests from earlier phases were skipped.

Phase 11 added an authenticated inbox, scheduled collection reminders, shop-scoped complaint management, a customer-visible response history, and a common public-service design across the portals. The [Phase 11 guide](notifications-and-complaints.md) documents the workflows and verification commands. Thirty-eight backend tests and seventeen browser tests passed, including a live PostgreSQL complaint and response flow. Fifteen optional earlier-phase browser tests require additional fixtures. The frontend build and PostgreSQL schema check passed.

Phase 12 added a government operations dashboard with date, district, shop, commodity and token status filters. The dashboard uses recorded data for monthly activity, queue wait, inventory and complaints. Shop and district summaries export as CSV or PDF. See the [government reporting guide](government-reporting.md) for metric definitions and verification. Thirty-nine backend tests and eighteen browser tests passed, including both export formats against PostgreSQL and Tamil layout on mobile. Sixteen earlier-phase live checks were skipped because their fixtures were absent. The frontend build passed.

Phase 13 sign-in hardening uses a shared PostgreSQL counter across API instances. Password sign-in allows ten requests per normalized email in each five-minute window. A blocked request receives HTTP 429 with a Retry-After header. Counters store a keyed digest of the email and are pruned opportunistically. This protects repeated attempts against one account. Traffic spread across many email addresses and other authentication endpoints requires separate controls. A bounded production load check followed the endpoint rollout.

The remaining auth paths use independent five-minute buckets. Limits are 12 registration requests per client and 4 per email, 60 password sign-in requests per client in addition to the 10 per email, 30 Firebase token exchanges and 120 refresh requests per client, and 60 logout, 240 identity reads, and 30 staff provisioning requests per authenticated user. Client limits use the platform-provided address on Vercel and the ASGI peer elsewhere. A shared public address can share a client allowance. The database stores keyed digests of bucket identities.

The Vercel check on 11 December 2026 completed 48 read-only requests at up to five concurrent requests across readiness, session identity, and shop discovery. All returned HTTP 200. Client-observed p50 was 269 ms, p95 was 574 ms, and the slowest request was 7,793 ms. Production also returned HTTP 429 with Retry-After for the fifth registration attempt for a disposable account. Refresh and sign-out passed, and the account was removed. This was a bounded check rather than a capacity benchmark.

Phase 14 verification covered all 17 live browser scenarios on Vercel across the initial run and a focused rerun. Government Admin, Shop Admin, Shop Staff, and Customer passed sign-in, session restoration, and sign-out. The suite also verified shop scoping, bookings and QR check-in, live queue transitions, inventory and receipts, complaints, forecasts, and CSV/PDF exports. All 21 separate development browser checks passed. The [Vercel deployment and rollback guide](vercel-deployment.md) documents migration order, live fixtures, and recovery steps. A production rollback and database restore were not exercised.

The 11 December 2026 Vercel rerun passed all 17 existing browser scenarios. The new focused scenario then followed one booking across all four roles. It verified slot creation, QR download and check-in, live queue position and service updates, a 3.25 kg distribution, a customer-visible receipt, deduction from stock and entitlement, and matching government report counts. The fixture runner exited successfully after cleanup. The 42 backend tests, 21 development browser tests, six component tests, and frontend build also passed.
