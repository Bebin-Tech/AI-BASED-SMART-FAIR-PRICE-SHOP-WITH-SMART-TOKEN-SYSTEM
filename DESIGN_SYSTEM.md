# Civic Modern design system

Civic Modern is the shared visual system for the public sign-in page and the customer, shop staff, shop admin and government admin portals.

## Tokens and typography

The source tokens live in `frontend/src/styles/civic.css`. Tailwind exposes the same values through `frontend/tailwind.config.js`. Use deep teal for actions, marigold for the core booking action and the counter in service, and semantic colors for status. Use the semantic text and surface tokens for dark mode. The theme control cycles between system, light and dark and stores the preference in this browser.

English uses Inter and Plus Jakarta Sans. Tamil uses Noto Sans Tamil. Fonts are packaged with the frontend. Token IDs and KPI values use tabular numerals.

## Components

- Import panels, buttons, status badges, feedback, OTP, dialogs and pagination from `components/ui`. An action that submits a request should use the loading state. An irreversible action should use a confirmation dialog with a plain-language description.
- Import tickets, slot selection, queue tracking, entitlement meters, shop cards, statistics and scrollable data tables from `components/domain/ServiceComponents`. Pass API records into these components. Use a visible label for every status.
- The customer has five mobile shortcuts and the full services menu. Administrators can open the page search with Ctrl+K or Command+K. The shell supports reduced motion and reports when browser connectivity is lost.
- Use a scoped scroll region for wide tables. Keep Tamil labels free to wrap. Use verified shop data for names, hours, availability and quantities.

For example, use `<StatusBadge status={booking.status} />` in a booking row. Avoid using an isolated colored dot for status or displaying a guessed count while a request is loading. Use `<Button loading={pending}>` for forms that send a request.

## Preview and verification

Open `/design-system` on the Vite development server. This route uses labelled preview fixtures and is excluded from production builds. From `frontend`, run `npm run test:components`, `npm run test:e2e` and `npm run build`. The Playwright checks cover axe on sign-in and the preview. Set `FPS_E2E_PORT` to use another local development port.

The redesign uses the existing FastAPI endpoints. Locations without coordinates and workflows without existing APIs, such as submitting complaint images or managing government shop accounts from the browser, require separate implementation.

## Current coverage

- The customer booking area provides a date field, selectable slot cards, a booking progress indicator, a token ticket and the existing authenticated QR download. The customer queue renders position and the number ahead from live queue records.
- Staff can scan a live camera feed on secure origins, upload an image, or paste the signed QR code for verification. The counter display uses the authorized shop queue and shows token numbers only. Distribution and inventory adjustments ask for confirmation before sending a request.
- Shop and government dashboards use shared statistics and scrollable tables. Existing server-side filters, pagination and report downloads remain the source of those results.

The brief also calls for a fully separate booking review step, token sharing, sortable columns and table selection and visibility controls. Those interactions are pending. Browser-based government shop and staffing administration, complaint attachments, and an accurate distance and map view need existing data and APIs to support them.
