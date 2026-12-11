"""Run disposable live browser fixtures against the Smart Fair Price Shop Vercel deployment."""

import base64
from contextlib import redirect_stdout
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
from secrets import token_hex, token_urlsafe
import subprocess
import sys
from time import sleep
from uuid import UUID

from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

import postgres_booking_smoke as booking
import postgres_demand_smoke as forecast
import postgres_distribution_smoke as distribution
import postgres_engagement_smoke as engagement
import postgres_government_smoke as government
import postgres_operations_smoke as operations
import postgres_queue_smoke as queue
from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.customer import Commodity, CustomerProfile, MonthlyEntitlement, RationCard
from app.models.engagement import Notification
from app.models.identity import AuditLog, AuthSession, Role, User
from app.services.bookings import service_today

ROOT = Path(__file__).resolve().parents[2]
PRODUCTION = "https://smart-fair-price-shop.vercel.app"


def decode_qr(png: bytes) -> str:
    with Image.open(BytesIO(png)) as image:
        rgba = image.convert("RGBA")
        payload = json.dumps([rgba.width, rgba.height, base64.b64encode(rgba.tobytes()).decode()])
    script = """
    const [width, height, data] = JSON.parse(require('fs').readFileSync(0, 'utf8'))
    const decoded = require('jsqr')(Uint8ClampedArray.from(Buffer.from(data, 'base64')), width, height)
    if (!decoded) process.exit(1)
    process.stdout.write(decoded.data)
    """
    return subprocess.run(["node", "-e", script], input=payload, text=True, capture_output=True, check=True,
                          timeout=15, cwd=ROOT / "frontend").stdout


def captured_fixture(module, engine, run, **kwargs):
    output = StringIO()
    with redirect_stdout(output):
        module.prepare(engine, run, **kwargs)
    return json.loads(output.getvalue())


def with_session(operation, engine, run):
    with Session(engine) as db, db.begin():
        return operation(db, run)


def create_profile_fixture(db, run):
    shop = db.scalar(select(operations.Shop).where(operations.Shop.code == f"OPSA-{run}"))
    shop.address = "Test collection counter, Chennai"
    shop.working_hours = "09:00–17:00 IST"
    district = db.get(operations.District, shop.district_id)
    credentials = {"email": f"phase14-{run}-customer@example.com", "password": token_urlsafe(28)}
    user = User(email=credentials["email"], role=Role.CUSTOMER, password_hash=passwords.hash(credentials["password"]))
    db.add(user)
    db.flush()
    card = RationCard(user_id=user.id, number_digest=token_hex(32), number_suffix="2771", household_size=3)
    commodity = Commodity(code=f"P14-{run}", name="Test rice allocation", unit="kg")
    db.add_all([card, commodity])
    db.flush()
    db.add(MonthlyEntitlement(ration_card_id=card.id, commodity_id=commodity.id,
                              month=service_today(datetime.now(UTC)).replace(day=1),
                              allocated_quantity=Decimal("20"), distributed_quantity=Decimal("3.125")))
    return {**credentials, "masked": "•••• 2771",
            "shop": {"code": shop.code, "name": shop.name, "district_name": district.name,
                     "address": shop.address, "working_hours": shop.working_hours}}


def clean_profile_fixture(db, run):
    users = select(User.id).where(User.email == f"phase14-{run}-customer@example.com")
    cards = select(RationCard.id).where(RationCard.user_id.in_(users))
    db.execute(delete(MonthlyEntitlement).where(MonthlyEntitlement.ration_card_id.in_(cards)))
    db.execute(delete(AuditLog).where(AuditLog.actor_id.in_(users)))
    for table in (RationCard, CustomerProfile, AuthSession, Notification):
        db.execute(delete(table).where(table.user_id.in_(users)))
    db.execute(delete(User).where(User.id.in_(users)))
    db.execute(delete(Commodity).where(Commodity.code == f"P14-{run}"))


def main():
    args = sys.argv[1:]
    recheck = "--recheck" in args
    flow = "--flow" in args
    predictions = "--predictions" in args
    audit = "--audit" in args
    household = "--household" in args
    complaints = "--complaints" in args
    assistant = "--assistant" in args
    if sum((recheck, flow, predictions, audit, household, complaints, assistant)) > 1:
        raise SystemExit("Choose one test mode")
    if household or assistant:
        flow = True
    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_UNPOOLED"]
    engine = build_engine(load_settings().database_url)
    run = token_hex(6)
    print(f"Vercel fixture identifier: {run}", flush=True)
    env = os.environ.copy()
    # The browser process needs only the generated fixture credentials.
    for name in tuple(env):
        if name.startswith(("DATABASE_", "POSTGRES_", "NEON_", "AWS_", "PG", "VERCEL_", "JWT_", "RATION_CARD_", "TOKEN_QR_")):
            env.pop(name)
    env["FPS_E2E_BASE_URL"] = PRODUCTION
    env.setdefault("PLAYWRIGHT_CHROMIUM_CHANNEL", "msedge")
    cleanup = []
    status = 1
    try:
        fixtures = {}
        for label, module in (("BOOKING", booking), ("DISTRIBUTION", distribution), ("OPERATIONS", operations),
                              ("FORECAST", forecast), ("QUEUE", queue), ("WAIT", queue),
                              ("ENGAGEMENT", engagement), ("GOVERNMENT", government)):
            if flow and label != "DISTRIBUTION":
                continue
            if predictions and label not in {"FORECAST", "BOOKING"}:
                continue
            if audit and label != "GOVERNMENT":
                continue
            if complaints and label != "ENGAGEMENT":
                continue
            if recheck and label not in {"OPERATIONS", "QUEUE", "GOVERNMENT"}:
                continue
            fixture_run = token_hex(6) if label == "WAIT" else run
            print(f"Preparing disposable {label.lower()} data ({fixture_run}).", flush=True)
            if module in (engagement, government):
                cleanup.append((with_session, (module.cleanup, engine, fixture_run)))
                if audit:
                    with Session(engine) as db, db.begin():
                        fixtures[label] = module.prepare(db, fixture_run, risk=True)
                else:
                    fixtures[label] = with_session(module.prepare, engine, fixture_run)
            else:
                module.BASE = PRODUCTION + "/api/v1"
                cleanup.append((module.cleanup, (engine, fixture_run)))
                kwargs = {}
                if module is queue:
                    kwargs["decode_qr"] = decode_qr
                if module is booking:
                    kwargs["register_customers"] = False
                fixtures[label] = captured_fixture(module, engine, fixture_run, **kwargs)
                if household:
                    fixture = fixtures[label]
                    with Session(engine) as db, db.begin():
                        card = db.scalar(select(RationCard).join(User).where(User.email == fixture["customer"]["email"]))
                        db.add(MonthlyEntitlement(ration_card_id=card.id, commodity_id=UUID(fixture["rice"]),
                            month=service_today(datetime.now(UTC)).replace(day=1), allocated_quantity=Decimal(8)))
                        fixture["household_card"] = str(card.id)
        if not flow and not predictions and not audit and not complaints:
            cleanup.append((with_session, (clean_profile_fixture, engine, run)))
            fixtures["CUSTOMER"] = with_session(create_profile_fixture, engine, run)
            env["FPS_E2E_LIVE_CREDENTIALS"] = json.dumps({
                "GOVERNMENT_ADMIN": {key: fixtures["GOVERNMENT"][key] for key in ("email", "password")},
                "SHOP_ADMIN": fixtures["OPERATIONS"]["admin"],
                "SHOP_STAFF": fixtures["OPERATIONS"]["staff"],
                "CUSTOMER": {key: fixtures["CUSTOMER"][key] for key in ("email", "password")},
            })
        for label, fixture in fixtures.items():
            env[f"FPS_E2E_{label}_FIXTURE"] = json.dumps(fixture)
        pattern = r"\blive (?:API|Phase (?:6|7)\b)" if recheck else r"\blive (?:API|Phase|government)"
        if flow:
            pattern = r"\blive Phase 14\b"
        if predictions:
            pattern = r"\blive Phase (?:5|10)\b"
        if audit:
            pattern = r"\blive government risk review\b"
        if complaints:
            pattern = r"\blive Phase 11\b"
        if assistant:
            pattern = r"\blive assistant\b"
        modes = {"--recheck", "--flow", "--predictions", "--audit", "--household", "--complaints", "--assistant"}
        additional = [argument for argument in args if argument not in modes]
        status = subprocess.run(
            ["node", "node_modules/@playwright/test/cli.js", "test", "--grep", pattern,
             "--timeout=65000", "--workers=1" if recheck or flow else "--workers=2", *additional],
            cwd=ROOT / "frontend", env=env,
        ).returncode
    finally:
        for remove, args in reversed(cleanup):
            try:
                for attempt in range(3):
                    try:
                        remove(*args)
                        break
                    except OperationalError:
                        if attempt == 2:
                            raise
                        engine.dispose()
                        sleep(attempt + 1)
            except Exception as error:
                print(f"Cleanup failed for {remove.__module__}.{remove.__name__}: {type(error).__name__}", file=sys.stderr)
                status = 1
        engine.dispose()
    return status


if __name__ == "__main__":
    sys.exit(main())
