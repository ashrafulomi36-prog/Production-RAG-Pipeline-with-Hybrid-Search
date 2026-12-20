"""Give documents uploaded before authentication to one user.

    python -m app.claim_legacy <user id>

The user id is the ``sub`` of that person's token (Supabase: Authentication >
Users > User UID). Until this is run, documents without an owner are invisible.
"""

import sys

from sqlalchemy import text

from app.core.config import get_settings
from app.db.migrate import ensure_schema
from app.db.session import build_engine
from app.db.tables import Base


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not 0 < len(argv[0]) <= 64:
        print(__doc__)
        return 2
    engine = build_engine(get_settings().sqlalchemy_url)
    Base.metadata.create_all(engine)
    ensure_schema(engine)
    with engine.begin() as connection:
        result = connection.execute(
            text("UPDATE documents SET owner_id = :owner WHERE owner_id IS NULL"), {"owner": argv[0]}
        )
    print(f"{result.rowcount} document(s) assigned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
