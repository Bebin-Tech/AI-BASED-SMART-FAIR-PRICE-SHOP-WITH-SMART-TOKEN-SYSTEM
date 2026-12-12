# Vercel deployment and rollback

## Production services

| Service | Project | Repository root | Production URL |
| --- | --- | --- | --- |
| React frontend | `smart-fair-price-shop` | `frontend/` | [Sign-in](https://smart-fair-price-shop.vercel.app/sign-in) |
| FastAPI | `smart-fair-price-shop-api` | `backend/` | [Readiness](https://smart-fair-price-shop-api.vercel.app/api/v1/health/ready) |
| PostgreSQL | `smart-fair-price-shop-db` | Neon Singapore | Vercel Storage |

Both projects build from GitHub `main`. The frontend proxies `/api` to FastAPI so refresh cookies remain same-origin. `VITE_FPS_WS_ORIGIN` points to the FastAPI origin for queue WebSockets. Keep the frontend origin in the backend's `CORS_ORIGINS` value.

## Deploy a release

Set `WEB_PUSH_PUBLIC_KEY` and sensitive `WEB_PUSH_PRIVATE_KEY` on the API project to enable restock Web Push. Use a persistent P-256 VAPID pair with the uncompressed public point and private scalar encoded as unpadded base64url. `WEB_PUSH_SUBJECT` can override the default HTTPS contact URI. Replacing the key pair requires customers to re-enroll their browsers.

1. Run backend tests, the frontend build, and relevant Playwright tests. Record the current production deployment URL for **each** project.
2. Review migrations and verify the backup or restore point in Neon. For changes that span releases, keep the schema compatible with the currently deployed API and its rollback target.
3. Apply backward-compatible migrations before pushing application code. Use the intended production project and the Neon direct connection for schema changes. Keep production connection strings and signing keys in Vercel, outside Git and browser-exposed variables.
4. Push `main`. Confirm both deployments reach Ready and the production domains point to the intended builds.
5. Check the frontend sign-in page, API readiness through the frontend, and a sign-in/refresh/sign-out for each role. For a release affecting queue or inventory, exercise booking, QR check-in, WebSocket updates, and a receipt on disposable records.

Use these commands from the repository root to inspect the production deployments and proxy readiness.

```powershell
npx vercel list smart-fair-price-shop --environment production --limit 2
npx vercel list smart-fair-price-shop-api --environment production --limit 2
npx vercel inspect <deployment-url> --logs
Invoke-RestMethod https://smart-fair-price-shop.vercel.app/api/v1/health/ready
```

For an approved schema upgrade, run Alembic from the repository root using the production project environment and Neon’s direct connection.

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
@'
import os
from alembic import command
from alembic.config import Config

os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_UNPOOLED"]
config = Config("backend/alembic.ini")
command.upgrade(config, "head")
command.current(config)
command.check(config)
'@ | npx vercel env run --project smart-fair-price-shop-api --environment production -- backend/.venv/Scripts/python.exe -
```

## Run live acceptance tests

Install backend and frontend dependencies first. Run from the repository root with authorization for both production Vercel and the Neon database. The suite creates randomly scoped fixtures, runs the live Playwright cases, and removes the fixture records afterward. It does not use the permanent CHN-001 accounts. The temporary credentials stay in process memory.

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
$env:PLAYWRIGHT_CHROMIUM_CHANNEL = 'msedge'
npx vercel env run --project smart-fair-price-shop-api --environment production -- backend/.venv/Scripts/python.exe backend/tests/vercel_e2e.py
```

Append `--flow` to prepare only the inventory and distribution fixtures and follow a single booking through all four roles. The shop admin creates a slot and configures stock and entitlements, the customer books and downloads the QR token, staff check it in and issue a receipt, and the government admin checks the completed token and receipt counts. The test waits for the real collection slot to open. Start it outside the last eight minutes of the day in India Standard Time.

Append `--recheck` to run only the four role session checks and the shop and queue cases with one browser worker. If fixture setup receives HTTP 429 from sign-in, wait for the five-minute rate-limit window to reset before retrying. Keep Playwright failure artifacts private because screenshots or snapshots can include disposable credentials. If fixture cleanup reports an error, use the printed fixture identifier to locate the exact test records before retrying cleanup.

Run the development browser suite separately for mock data, mocked Firebase SMS, and the development-only design preview. The production suite exercises real password sessions and portal workflows. Firebase OTP requires separate production provisioning and a verified test phone. Background reminders and model training need a scheduled execution check during an idle period.

To audit module and detail pages across all four roles at 1366, 769, 360, and 320 pixels, run the layout suite from the repository root. It checks document overflow and controls outside the viewport. Scrollable tables are allowed to scroll within their own regions. The runner populates its own accounts, bookings, receipts, and complaints and removes them afterward.

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
npx vercel env run --project smart-fair-price-shop-api --environment production -- backend/.venv/Scripts/python.exe backend/tests/vercel_layout.py
```

## Rerun the monthly publication test on a Vercel preview

GitHub Actions runs [Monthly publication preview](../.github/workflows/publication-preview.yml) on the first day of each month at 04:23 UTC (09:53 IST). To run it on demand, choose **Actions → Monthly publication preview → Run workflow** on `main`.

Configure the GitHub Actions environment named `publication-preview` before the first run:

| Setting | Value |
| --- | --- |
| Secret `PUBLICATION_DATABASE` | A direct TLS PostgreSQL URI for a maintenance database named `smartration_ci` on a dedicated non-production PostgreSQL instance. The CI login must be able to create databases and drop the databases it creates. |
| Secret `PUBLICATION_VERCEL_TOKEN` | A token scoped to the Vercel workspace used for the disposable previews, with permission to create and delete projects, deploy previews, and set aliases. |
| Variable `PUBLICATION_VERCEL_SCOPE` | The slug of that Vercel workspace. |

Each run creates a fresh database and two uniquely named Vercel projects. The initial deployment on each temporary project is an inert placeholder, since Vercel assigns a new project's first deployment to its production target. The application is deployed to the temporary projects' Preview targets. The workflow uses generated credentials, seeds synthetic records, and calls the eligibility endpoint twice. Playwright signs in to the preview and approves the synthetic month through the UI. The cleanup step runs after success or failure. If a runner is lost before cleanup, use the resource names printed in the workflow log to remove the disposable projects and database.

### Run the preview test manually

1. Provision an empty disposable PostgreSQL database with a dedicated login. Verify the database name and login before migrating or seeding. The existing Vercel Preview database settings have pointed at the production database, so configure the disposable API explicitly. Apply `alembic upgrade head` with `DATABASE_URL` set to the disposable database and the repository's backend environment active.
2. Deploy the API and frontend as Vercel Preview deployments. Set the API's `DATABASE_URL` to the disposable database, supply fresh preview-only signing keys and a `CRON_SECRET`, and set `CORS_ORIGINS` to the exact frontend preview origin. A stable preview alias lets you set this origin before deploying the API. In the frontend preview copy of `vercel.json`, point the `/api/:path*` rewrite at the **preview API**, then verify `/api/v1/health/ready` through the frontend. The browser and the frontend rewrite both need access to their respective previews.
3. Seed one active Government Admin with a disposable password and 11 synthetic completed distributions for one shop in the most recent completed month in IST. Give each distribution its own completed booking and distinct ration card. The fixture setup in [test_transparency.py](../backend/tests/test_transparency.py) shows the required records and relationships. Start with an empty inbox and no publication snapshots.
4. Invoke the eligibility endpoint twice with the preview's bearer secret. Vercel schedules cron jobs on production deployments, so use explicit requests on the preview. Expect the first call to return 12 checked months, one eligible month, and one notification. The second call should return zero new notifications.

```powershell
# Set the preview URLs and load the two secrets into your shell first.
# Required secrets: FPS_PREVIEW_CRON_SECRET and FPS_PREVIEW_ADMIN_PASSWORD.
$previewApi = 'https://your-api-preview.vercel.app'
$previewWeb = 'https://your-frontend-preview.vercel.app'
$headers = @{ Authorization = "Bearer $env:FPS_PREVIEW_CRON_SECRET" }
$job = "$previewApi/api/v1/cron/publication-eligibility"
Invoke-RestMethod $job -Headers $headers
Invoke-RestMethod $job -Headers $headers

$env:FPS_E2E_BASE_URL = $previewWeb
$env:FPS_PUBLICATION_PREVIEW = @{
    month = '<YYYY-MM-01 used in the seed>'
    email = '<disposable Government Admin email>'
    password = $env:FPS_PREVIEW_ADMIN_PASSWORD
} | ConvertTo-Json -Compress

Push-Location frontend
try {
    npm ci
    npx playwright install chromium
    npx playwright test tests/publication-preview.spec.js --workers=1 --trace=off
} finally {
    Pop-Location
    Remove-Item Env:FPS_PUBLICATION_PREVIEW, Env:FPS_E2E_BASE_URL
}
```

The test signs in, follows the single alert to the correct month, verifies that the signed-out public view is empty, and approves the snapshot through the UI. It then checks that the public API returns exactly the approved month, ten rounded distributions, and a withheld shop count. Approval writes to the disposable database. Reset the fixture before another run, then remove the disposable database, login, and previews after testing.

## Roll back an application release

1. Identify which project regressed. Record the failing commit, deployment URL, and affected route. Inspect runtime logs and readiness.
2. Select the most recent known-good production deployment for the affected project. If it is an API rollback, verify compatibility with the current database schema first. Roll back both projects only when their API contract requires it.
3. Run `npx vercel rollback <known-good-production-url>` and `npx vercel rollback status <project-name>`. Vercel Hobby rollback is limited to the previous production deployment. The operation redirects production traffic to the selected deployment.
4. Verify readiness through the frontend, sign in and refresh, then check the affected workflow. GitHub still contains the newer code. Prepare the fix there.
5. To restore automatic production assignment after a rollback, promote the validated fixed deployment using `npx vercel promote <fixed-deployment-url>`.

Vercel rollback leaves PostgreSQL data and schema at their current state. Prefer a backward-compatible schema and a forward fix. For a database incident, check the project's actual Neon recovery window and create an isolated recovery branch from the chosen point before considering a production cutover. Verify the schema, stock ledger, receipts, and writes made after the recovery point. Obtain explicit approval before replacing any production database or reverting a destructive migration. Rehearse restoration on a non-production branch.

See [Vercel Instant Rollback](https://vercel.com/docs/instant-rollback) and [Neon instant restore](https://neon.com/docs/postgres/backup-restore/branch-restore).
