# AI-Based Smart Fair Price Shop with Smart Token System

Phase 1 establishes the development stack and a service status page that calls FastAPI. The API evaluates database readiness by running a SQL query. See [the implementation plan](docs/implementation-plan.md) for the remaining phases.

## Start locally with Docker

Requires Docker Desktop with Docker Compose and access to Docker Hub, npm, and PyPI for the initial build. In PowerShell, from the repository root, run:

```powershell
Copy-Item .env.example .env
docker compose up --build --detach --wait
docker compose ps
Invoke-RestMethod http://localhost:8000/api/v1/health/live
Invoke-RestMethod http://localhost:8000/api/v1/health/ready
Invoke-RestMethod http://localhost:5173/api/v1/health/ready
```

Open [the React status page](http://localhost:5173/) or [the FastAPI documentation](http://localhost:8000/docs). Postgres uses a named volume and is accessible to the Compose services. FastAPI and Vite are bound to host loopback. The Vite development server forwards requests under /api to FastAPI. Run docker compose down to stop the services and retain database data.

## Run and test outside Docker

Requires Python 3.13 and Node.js 24. Use an existing PostgreSQL server and set POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, and POSTGRES_PASSWORD in the API shell, or provide DATABASE_URL with the postgresql+psycopg dialect. The Compose .env supplies values to Compose. A manually launched Uvicorn process reads its own environment.

```powershell
Set-Location backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m uvicorn app.main:app --reload
```

In another shell, from the repository root:

```powershell
Set-Location frontend
npm ci
npm run build
npm run dev -- --host 127.0.0.1
```

The API tests use SQLite to exercise real SQL execution and the unavailable-database response. The Compose smoke check exercises the PostgreSQL driver and routing through the frontend proxy. The health endpoints expose status only. Liveness reports that the API can serve requests. Readiness returns HTTP 503 until the database query succeeds.

## Deployment scope

The Compose stack is for development. Phase 14 will define the deployed frontend serving strategy, HTTPS termination, secrets, database migrations, backups, monitoring, and rollback procedures after the application passes integration, security, and performance checks.
