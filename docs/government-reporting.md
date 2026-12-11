# Phase 12 government reporting

Sign in as a government administrator to open the operations dashboard. Select a service date range, district, shop, commodity or token status, then apply the filters. Group the report by shop or district. The monthly chart has an expandable data table for keyboard and screen-reader access.

## How the metrics are counted

- Booking metrics use the token's scheduled service day in India Standard Time. Pending includes active booking and queue statuses. Completed tokens and recorded distribution receipts are shown separately.
- A commodity filter includes receipts containing that commodity. It also narrows current inventory and low-stock counts. A booking can cover several commodities and has no commodity field.
- The active customer count is system-wide by default. District filtering uses customer profile districts. A shop filter counts active customers who have booked at that shop.
- Today's bookings and customers currently waiting use the current service day. Stock covers active shops, uses each configured low-stock threshold, and totals quantities separately by unit. Open complaints include open and in-review cases.
- The monthly chart counts unique customers with bookings within each displayed month. The observed wait card uses up to 500 recent queue records in the date range with recorded check-in and call times. The separate model report provides training data provenance, validation results, and model availability.

## Reports and API

The CSV and PDF buttons download district or shop summaries for the applied filters across all pages. Exports allow up to 1,000 rows and report ranges allow up to 366 calendar days. CSV preserves Unicode names and prefixes spreadsheet formula-like values. PDF uses English labels and a standard Latin font. Use CSV when shop or district names contain Tamil characters.

Government-only API routes are documented in FastAPI OpenAPI at `/docs`.

- `GET /api/v1/government/report-options`
- `GET /api/v1/government/overview`
- `GET /api/v1/government/reports/csv`
- `GET /api/v1/government/reports/pdf`

The dashboard reuses the existing booking, distribution, queue, stock, complaint and identity data. This phase requires no schema migration.

## Verification

Run `python -m pytest -q` from `backend` and `npm run build` and `npm run test:e2e` from `frontend`. The live government browser test uses the disposable PostgreSQL fixture script at `backend/tests/postgres_government_smoke.py`. Pass its generated fixture to Playwright through `FPS_E2E_GOVERNMENT_FIXTURE` and remove the fixture after testing.
