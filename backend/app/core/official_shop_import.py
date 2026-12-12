"""Import the Tamil Nadu subset of the pinned BharatMaps DoFD PDS release."""

from argparse import ArgumentParser
from hashlib import file_digest
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.database.connection import build_engine
from app.models.customer import OfficialShop
from app.models.identity import District

SHA256 = "a4aa01ba4545fdb337b8bb4e9a3e711e760b1b872869f9d1af5e0ecc64031815"
DISTRICT_NAMES = {
    "Kanchipuram": "Kancheepuram", "Thiruvallur": "Tiruvallur", "Thiruvarur": "Tiruvarur",
    "Tuticorin": "Thoothukudi", "Villupuram": "Viluppuram",
}
SHOP_COUNT = 34_770
DISTRICT_COUNT = 38
NAMAKKAL_SOURCE = "https://tnlasdigital.tn.gov.in/jspui/retrieve/896801#page=183"
TIRUPPUR_SOURCE = "https://www.tnlasdigital.tn.gov.in/jspui/retrieve/939444#page=55"
TIRUCHENGODE_AREAS = {
    "08CC005PN": "தொல்லப்பட்டி",
    "08CC006PN": "கூட்டப்பள்ளி-1",
    "08CC008PN": "சூரியம்பாளையம்-1",
    "08CC010PN": "பாடாவி-1",
    "08CC011PN": "பாடாவி-2",
    "08CC013PN": "காந்தி நகர்-2",
    "08CC015PN": "சூரியம்பாளையம்-2",
    "08CC018PN": "பக்கவாச்சலம் நகர்",
    "08CC021PN": "காட்டுப்பாளையம்",
    "08CC023PN": "கூட்டப்பள்ளி-2",
    "08CC027PN": "காந்தி நகர்-3",
}


def published_details(code, district):
    if district == "Namakkal" and code in TIRUCHENGODE_AREAS:
        return f"{TIRUCHENGODE_AREAS[code]}, Tiruchengode, Namakkal", None, NAMAKKAL_SOURCE
    if district == "Tiruppur" and code == "32BB105PN":
        return "SRV Nagar, Ward 5, Tiruppur", "09:00–13:00, 14:00–18:00", TIRUPPUR_SOURCE
    return None, None, None


def read_snapshot(path):
    import duckdb  # Optional tool used only for this offline import.

    with path.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != SHA256:
            raise ValueError("Parquet file does not match the verified BharatMaps snapshot.")
    with duckdb.connect() as data:
        rows = data.execute(
            """SELECT trim(fpscode), dtname, nullif(trim(vilname11), ''), nullif(trim(sdtname), ''),
                      CASE WHEN bbox.ymin = bbox.ymax AND bbox.xmin = bbox.xmax
                            AND bbox.ymin BETWEEN 8 AND 14 AND bbox.xmin BETWEEN 76 AND 81
                           THEN bbox.ymin END,
                      CASE WHEN bbox.ymin = bbox.ymax AND bbox.xmin = bbox.xmax
                            AND bbox.ymin BETWEEN 8 AND 14 AND bbox.xmin BETWEEN 76 AND 81
                           THEN bbox.xmin END
               FROM read_parquet(?) WHERE stname = 'TAMIL NADU' AND statecode = '33' AND state_lgd = 33
               ORDER BY trim(fpscode)""",
            [str(path)],
        ).fetchall()
    if len(rows) != SHOP_COUNT or len({code for code, *_ in rows}) != SHOP_COUNT:
        raise ValueError("Unexpected Tamil Nadu shop count or duplicate shop codes.")
    if len({district for _, district, *_ in rows}) != DISTRICT_COUNT:
        raise ValueError("The snapshot does not cover all Tamil Nadu districts.")
    return rows


def import_snapshot(engine, rows):
    insert = postgres_insert if engine.dialect.name == "postgresql" else sqlite_insert
    with Session(engine) as db, db.begin():
        districts = dict(db.execute(select(District.name, District.id)).all())
        records = []
        for code, district, locality, taluk, latitude, longitude in rows:
            address, hours, source = published_details(code, district)
            records.append({
                "id": uuid5(NAMESPACE_URL, f"https://bharatmaps.gov.in/pds/2023/TN/{code}"),
                "code": code, "district_id": districts[DISTRICT_NAMES.get(district, district)],
                "locality": locality, "taluk": taluk, "latitude": latitude, "longitude": longitude,
                "address": address, "working_hours": hours, "details_source": source,
            })
        stmt = insert(OfficialShop)
        fields = ("latitude", "longitude", "address", "working_hours", "details_source")
        stmt = stmt.on_conflict_do_update(
            index_elements=["code"],
            set_={field: func.coalesce(stmt.excluded[field], OfficialShop.__table__.c[field]) for field in fields},
        )
        for start in range(0, len(records), 1000):
            db.execute(stmt.values(records[start:start + 1000]))
        counts = db.execute(
            select(func.count(), func.count(func.distinct(OfficialShop.district_id))).select_from(OfficialShop)
        ).one()
        if tuple(counts) != (SHOP_COUNT, DISTRICT_COUNT):
            raise ValueError(f"Unexpected shop directory totals: {tuple(counts)}")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    rows = read_snapshot(args.snapshot)
    engine = build_engine(load_settings().database_url)
    try:
        import_snapshot(engine, rows)
    finally:
        engine.dispose()
    print(f"Verified {SHOP_COUNT:,} official shop listings across {DISTRICT_COUNT} districts.")


if __name__ == "__main__":
    main()
