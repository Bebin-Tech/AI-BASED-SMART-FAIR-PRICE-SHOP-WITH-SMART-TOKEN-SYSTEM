"""Populate the Tamil Nadu Government district directory."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0014_tamil_nadu_districts"
down_revision = "0013_public_statistics"
branch_labels = None
depends_on = None

DISTRICTS = (
    "Ariyalur", "Chengalpattu", "Chennai", "Coimbatore", "Cuddalore",
    "Dharmapuri", "Dindigul", "Erode", "Kallakurichi", "Kancheepuram",
    "Kanniyakumari", "Karur", "Krishnagiri", "Madurai", "Mayiladuthurai",
    "Nagapattinam", "Namakkal", "Perambalur", "Pudukkottai", "Ramanathapuram",
    "Ranipet", "Salem", "Sivaganga", "Tenkasi", "Thanjavur", "Theni",
    "The Nilgiris", "Thoothukudi", "Tiruchirappalli", "Tirunelveli",
    "Tirupathur", "Tiruppur", "Tiruvallur", "Tiruvannamalai", "Tiruvarur",
    "Vellore", "Viluppuram", "Virudhunagar",
)

ALIASES = {
    "Chengalpattu": ("Chengalputtu",),
    "Kancheepuram": ("Kanchipuram",),
    "Kanniyakumari": ("Kanyakumari",),
    "Ranipet": ("Ranipettai",),
    "Sivaganga": ("Sivagangai",),
    "The Nilgiris": ("Nilgiris",),
    "Thoothukudi": ("Thoothukkudi", "Tuticorin"),
    "Tirupathur": ("Tirupattur",),
    "Tiruvallur": ("Thiruvallur",),
    "Tiruvarur": ("Thiruvarur",),
    "Viluppuram": ("Villupuram",),
}


def upgrade():
    districts = sa.table("districts", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
    connection = op.get_bind()
    existing = {name.casefold(): (district_id, name) for district_id, name in connection.execute(
        sa.select(districts.c.id, districts.c.name).order_by(districts.c.name)
    )}
    for name in DISTRICTS:
        alternatives = (name, *ALIASES.get(name, ()))
        match = next((existing[value.casefold()] for value in alternatives if value.casefold() in existing), None)
        if match is None:
            connection.execute(districts.insert().values(id=uuid4(), name=name))
        elif match[1] != name:
            connection.execute(districts.update().where(districts.c.id == match[0]).values(name=name))


def downgrade():
    # Retain directory records because shops and customer profiles may reference them.
    pass
