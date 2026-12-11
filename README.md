# AI-Based Smart Fair Price Shop with Smart Token System

The local stack runs React, FastAPI, and PostgreSQL. The API supports account registration, login, and role-based access. See [the authentication guide](docs/authentication.md) for API and database details, and [the implementation plan](docs/implementation-plan.md) for the phase sequence.

## Start locally with Docker

Requires Docker Desktop with Docker Compose and access to Docker Hub, npm, and PyPI for the initial build. In PowerShell, from the repository root, run:

```powershell
Copy-Item .env.example .env
foreach ($keyName in 'JWT_SECRET', 'RATION_CARD_KEY', 'TOKEN_QR_KEY') {
    $secret = node -e "console.log(require('node:crypto').randomBytes(32).toString('hex'))"
    (Get-Content .env) -replace "^${keyName}=$", "${keyName}=$secret" | Set-Content -Encoding ascii .env
}
Remove-Variable secret
docker compose up --build --detach --wait
docker compose ps
Invoke-RestMethod http://localhost:8000/api/v1/health/live
Invoke-RestMethod http://localhost:8000/api/v1/health/ready
Invoke-RestMethod http://localhost:5173/api/v1/health/ready
```

Open [the React sign-in page](http://localhost:5173/) or [the FastAPI documentation](http://localhost:8000/docs). Customers can create an account in React. Administrators and staff sign in with accounts provisioned for their role. Select English or தமிழ் in the header to set the language for this browser. Postgres uses a named volume and is accessible to the Compose services. The Vite development server forwards requests under /api to FastAPI. Run docker compose down to stop the services and retain database data.

Generate the secrets once for each environment and keep their values across restarts. Existing local installations can add any missing line with an empty value and run the same generation command. The API keeps its public health routes available when no signing secret is configured.

The [customer portal guide](docs/customer-portal.md) explains shop catalog import, ration-card registration, and entitlement reads. To populate your local catalog, import approved shop details using the documented command.

The [token booking guide](docs/token-booking.md) covers slot setup, daily limits, booking changes, QR download and verification, and the PostgreSQL concurrency tests.

The [live queue guide](docs/live-queues.md) covers customer check-in and queue tracking, staff calls, WebSocket configuration, and the live concurrency tests.

The [shop operations guide](docs/shop-operations.md) covers the admin and staff dashboards, customer and booking views, and role-permission tests.

The [inventory and distribution guide](docs/inventory-distribution.md) covers commodity setup, stock movements, monthly entitlements, digital receipts, and the PostgreSQL concurrency checks.

The [waiting-time prediction guide](docs/waiting-time-prediction.md) covers queue estimates, the training pipeline, simulated evaluation, retraining, and model provenance.

The [stock demand forecasting guide](docs/stock-demand-forecasting.md) covers shop forecasts, stock utilization, replenishment recommendations, and CSV reports.

The [notifications and complaints guide](docs/notifications-and-complaints.md) covers reminders, customer complaints, administrator responses, and the shared portal design.

## Provision the first government administrator

Run the following command with the stack running. The command prompts for the password and stores its Argon2id hash. Use the email address and password in the login endpoint. Shop administrators and staff are provisioned for an existing shop through the government-only API.

```powershell
docker compose exec api python -m app.core.bootstrap admin@example.com
```

## Run and test outside Docker

Requires Python 3.13 and Node.js 24. Use an existing PostgreSQL server and set POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, and POSTGRES_PASSWORD in the API shell, or provide DATABASE_URL with the postgresql+psycopg dialect. The Compose .env supplies values to Compose. A manually launched Uvicorn process reads its own environment.

```powershell
Set-Location backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --reload
```

In another shell, from the repository root:

```powershell
Set-Location frontend
npm ci
npm run build
npm run dev -- --host 127.0.0.1
```

Set JWT_SECRET in the API shell to enable authentication during a manual run. For an HTTP-only local browser session, set AUTH_SECURE_COOKIES to false. Use the default secure cookie setting with HTTPS. The API tests run with SQLite and the Compose stack uses PostgreSQL. Liveness reports that the API can serve requests. Readiness returns HTTP 503 until the database query succeeds.

## Browser tests

From frontend, run npm ci, npx playwright install chromium, and npm run test:e2e. The suite starts a dev server and covers the four role portals, direct navigation, sign-in validation, simulated phone sign-in, and Tamil navigation on a mobile viewport. To use an installed Microsoft Edge browser on Windows, set PLAYWRIGHT_CHROMIUM_CHANNEL to msedge and skip the Chromium installation.

To run against a local Compose stack, set FPS_E2E_BASE_URL to http://localhost:5173 and FPS_E2E_LIVE_CREDENTIALS to JSON keyed by role. Each value contains the email and password of a disposable test account. The two shop-role test accounts require exactly one active shop assignment. Keep these values in the test process environment. Use the Playwright filter -g "live API" to run just the real account tests.

## Deployment scope

The Compose stack is for development. Phase 14 will define the deployed frontend serving strategy, HTTPS termination, secrets, database migrations, backups, monitoring, and rollback procedures after the application passes integration, security, and performance checks.

The [government reporting guide](docs/government-reporting.md) covers dashboard metrics, filters, and CSV and PDF exports.
