"""Provision, test, and remove a disposable publication preview."""

from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import re
from secrets import token_hex, token_urlsafe
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from alembic import command
from alembic.config import Config
import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.security import passwords
from app.database.connection import build_engine
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import RationCard
from app.models.identity import District, Role, Shop, User
from app.models.inventory import Distribution
from app.services.bookings import service_today
from app.services.demand import shift_month

ROOT = Path(__file__).resolve().parents[2]


def control_database():
    source = os.environ.get("PUBLICATION_DATABASE", "")
    if not source:
        raise SystemExit("Set PUBLICATION_DATABASE in the publication-preview environment.")
    url = make_url(source)
    if url.drivername != "postgresql" or url.database != "smartration_ci" or not url.host:
        raise SystemExit("PUBLICATION_DATABASE must be a direct PostgreSQL URI for smartration_ci.")
    if url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
        raise SystemExit("PUBLICATION_DATABASE must require TLS.")
    return url


def vercel(*args, cwd=ROOT, timeout=300):
    scope = os.environ.get("PUBLICATION_VERCEL_SCOPE")
    token = os.environ.get("VERCEL_TOKEN")
    if not scope or not token:
        raise RuntimeError("Set the publication preview Vercel token and scope.")
    result = subprocess.run(
        ["vercel", *args, "--scope", scope, "--token", token],
        cwd=cwd, capture_output=True, text=True, timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError(f"Vercel {args[0]} failed (exit {result.returncode}). Inspect the disposable project in Vercel.")
    return result.stdout


def store_resource(state, kind, name):
    resources = json.loads(state.read_text()) if state.exists() else []
    resources.append([kind, name])
    state.write_text(json.dumps(resources))
    print(f"Recorded disposable {kind} {name}.", flush=True)


def deploy(folder, name, state, variables=()):
    # The first deployment of a new Vercel project is its production target.
    # Use an inert placeholder so application code and credentials go to Preview only.
    stub = folder.parent / f"{name}-stub"
    stub.mkdir()
    (stub / "index.html").write_text("Disposable publication preview placeholder")
    store_resource(state, "project", name)
    vercel("deploy", "--yes", "--create-if-missing", "--prod", "--no-wait", "--project", name, cwd=stub)
    protection = folder.parent / "protection.json"
    protection.write_text('{"ssoProtection":null}')
    vercel("api", f"/v9/projects/{name}", "-X", "PATCH", "--input", str(protection))
    output = vercel("deploy", "--yes", "--environment", "preview", "--project", name, "--json",
                    *(value for variable in variables for value in ("--env", variable)), cwd=folder)
    match = re.search(r"https://[a-z0-9.-]+\.vercel\.app", output)
    if not match:
        raise RuntimeError("Vercel did not return a preview URL.")
    return match.group(0)


def read_json(url, key=None):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    for attempt in range(5):
        try:
            with urlopen(Request(url, headers=headers), timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if attempt == 4 or error.code not in {404, 502, 503, 504}:
                raise
            sleep(3)
    raise AssertionError("Unreachable")


def seed(engine, email, password):
    now = datetime.now(UTC)
    month = shift_month(service_today(now).replace(day=1), -1)
    with Session(engine) as db, db.begin():
        district = District(name="Synthetic district")
        actor = User(role=Role.SHOP_STAFF)
        admin = User(role=Role.GOVERNMENT_ADMIN, email=email, password_hash=passwords.hash(password))
        db.add_all([district, actor, admin])
        db.flush()
        shop = Shop(district_id=district.id, code="PUB-TEST", name="Synthetic private fixture shop")
        db.add(shop)
        db.flush()
        slot = BookingSlot(shop_id=shop.id, service_date=month, starts_at=now, ends_at=now + timedelta(hours=1), capacity=11)
        db.add(slot)
        db.flush()
        for index in range(11):
            user = User(role=Role.CUSTOMER)
            db.add(user)
            db.flush()
            card = RationCard(user_id=user.id, number_digest=token_hex(32), number_suffix="9911", household_size=1)
            db.add(card)
            db.flush()
            booking = TokenBooking(customer_id=user.id, ration_card_id=card.id, shop_id=shop.id, slot_id=slot.id,
                                   service_date=month, daily_number=index + 1, status=TokenStatus.COMPLETED)
            db.add(booking)
            db.flush()
            db.add(Distribution(booking_id=booking.id, shop_id=shop.id, actor_id=actor.id, month=month,
                                receipt_number=f"PRIVATE-PREVIEW-{index}", token_number=f"T-{index}", shop_name=shop.name))
    return month.isoformat()


def run(state, run_id):
    control = control_database()
    if not os.environ.get("PUBLICATION_VERCEL_SCOPE") or not os.environ.get("VERCEL_TOKEN"):
        raise SystemExit("Set the publication preview Vercel token and scope.")
    database = f"pubci_{run_id}"
    email, password = f"{database}@example.com", token_urlsafe(24)
    cron_key = token_urlsafe(32)
    with psycopg.connect(control.render_as_string(hide_password=False), autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(database)))
    store_resource(state, "database", database)
    target = control.set(drivername="postgresql+psycopg", database=database)
    os.environ["DATABASE_URL"] = target.render_as_string(hide_password=False)
    command.upgrade(Config(str(ROOT / "backend" / "alembic.ini")), "head")
    engine = build_engine(target)
    try:
        month = seed(engine, email, password)
    finally:
        engine.dispose()

    suffix = run_id.replace("_", "-")
    host = f"smartration-ci-review-{suffix}.vercel.app"
    with TemporaryDirectory(prefix="publication-preview-") as temp:
        work = Path(temp)
        archive = work / "source.zip"
        subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), "HEAD", "backend", "frontend"],
                       cwd=ROOT, check=True)
        with ZipFile(archive) as repository:
            repository.extractall(work)
        # The synthetic preview invokes the endpoint directly. It needs no schedule.
        api_config = work / "backend" / "vercel.json"
        config = json.loads(api_config.read_text())
        config.pop("crons", None)
        api_config.write_text(json.dumps(config))
        api = deploy(work / "backend", f"smartration-ci-api-{suffix}", state, (
            f"DATABASE_URL={os.environ['DATABASE_URL']}", f"JWT_SECRET={token_urlsafe(36)}",
            f"RATION_CARD_KEY={token_urlsafe(36)}", f"TOKEN_QR_KEY={token_urlsafe(36)}",
            f"CRON_SECRET={cron_key}", f"CORS_ORIGINS=https://{host}", "WAIT_TRAIN_SECONDS=0"))
        job = api + "/api/v1/cron/publication-eligibility"
        assert read_json(job, cron_key) == {"months_checked": 12, "eligible_months": 1, "notifications_created": 1}
        assert read_json(job, cron_key)["notifications_created"] == 0
        assert read_json(api + "/api/v1/public/statistics") == []

        frontend_config = work / "frontend" / "vercel.json"
        config = json.loads(frontend_config.read_text())
        proxy = next(rule for rule in config["rewrites"] if rule["source"] == "/api/:path*")
        proxy["destination"] = api + "/api/:path*"
        config.update(buildCommand="npm run build", installCommand="npm ci")
        frontend_config.write_text(json.dumps(config))
        frontend = deploy(work / "frontend", f"smartration-ci-web-{suffix}", state)
        vercel("alias", "set", frontend, host)
        frontend = f"https://{host}"
        assert read_json(frontend + "/api/v1/public/statistics") == []
        browser_env = {key: val for key, val in os.environ.items()
                       if key not in {"DATABASE_URL", "PUBLICATION_DATABASE", "VERCEL_TOKEN", "PLAYWRIGHT_CHROMIUM_CHANNEL"}}
        browser_env.update(FPS_E2E_BASE_URL=frontend,
                           FPS_PUBLICATION_PREVIEW=json.dumps({"month": month, "email": email, "password": password}))
        subprocess.run(["npx", "playwright", "test", "tests/publication-preview.spec.js", "--workers=1",
                        "--trace=off"], cwd=ROOT / "frontend", env=browser_env, timeout=150, check=True)
        assert read_json(job, cron_key)["eligible_months"] == 0


def cleanup(state, run_id):
    if not state.exists():
        return
    suffix = run_id.replace("_", "-")
    failures = []
    for kind, name in reversed(json.loads(state.read_text())):
        try:
            if kind == "project" and name in {f"smartration-ci-api-{suffix}", f"smartration-ci-web-{suffix}"}:
                vercel("api", f"/v9/projects/{name}", "-X", "DELETE", "--dangerously-skip-permissions", timeout=45)
            elif kind == "database" and name == f"pubci_{run_id}":
                with psycopg.connect(control_database().render_as_string(hide_password=False), autocommit=True) as db:
                    db.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
            else:
                raise ValueError("Resource does not belong to this run.")
            print(f"Removed disposable {kind} {name}.", flush=True)
        except (RuntimeError, ValueError, psycopg.Error, subprocess.TimeoutExpired):
            failures.append(name)
    if failures:
        raise SystemExit("Cleanup failed for these disposable resources: " + ", ".join(failures))
    state.unlink()


if __name__ == "__main__":
    identifier = os.environ["PUBLICATION_RUN"]
    if not re.fullmatch(r"\d{1,18}_\d{1,5}", identifier):
        raise SystemExit("Expected a GitHub run ID and attempt.")
    state_file = Path(os.environ["PUBLICATION_STATE"])
    if sys.argv[1:] == ["--cleanup"]:
        cleanup(state_file, identifier)
    else:
        run(state_file, identifier)
