from argparse import ArgumentParser

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.database.connection import build_engine
from app.models.identity import District, Shop


def main() -> None:
    parser = ArgumentParser(description="Import an active ration shop and its district into the catalog")
    for name in ("district", "code", "name"):
        parser.add_argument(f"--{name}", required=True)
    for name in ("locality", "address", "working-hours"):
        parser.add_argument(f"--{name}")
    data = vars(parser.parse_args())
    limits = {"district": 100, "code": 32, "name": 120, "locality": 100, "address": 240, "working_hours": 120}
    for field, limit in limits.items():
        if data[field] is not None:
            data[field] = data[field].strip()
            if not 1 <= len(data[field]) <= limit:
                parser.error(f"{field} must contain 1 to {limit} characters")

    engine = build_engine(load_settings().database_url)
    try:
        with Session(engine) as db:
            district_name = data.pop("district")
            district = db.scalar(select(District).where(District.name == district_name))
            if district is None:
                district = District(name=district_name)
                db.add(district)
                db.flush()
            shop = Shop(district_id=district.id, **data)
            db.add(shop)
            db.commit()
    except IntegrityError:
        parser.error("That shop code or district already exists. Check the catalog and retry.")
    finally:
        engine.dispose()
    print("Shop imported")


if __name__ == "__main__":
    main()
