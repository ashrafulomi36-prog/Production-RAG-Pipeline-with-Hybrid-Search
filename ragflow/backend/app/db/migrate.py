"""Schema changes for databases created before a column existed (no Alembic yet)."""

from sqlalchemy import Engine, inspect, text


def ensure_schema(engine: Engine) -> None:
    """Idempotent. ``create_all`` adds new tables; this adds new columns to old ones."""
    columns = {column["name"] for column in inspect(engine).get_columns("documents")}
    if "owner_id" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE documents ADD COLUMN owner_id VARCHAR(64)"))
            connection.execute(
                text("CREATE INDEX IF NOT EXISTS ix_documents_owner_id ON documents (owner_id)")
            )


def secure_for_supabase(engine: Engine, tables: list[str]) -> None:
    """Keep the backend's tables out of Supabase's public data API.

    Supabase exposes every table in ``public`` to anyone holding the (public) anon key
    unless Row Level Security is on. These tables are for the backend only, which
    connects as the database owner and is not affected, so RLS is enabled with no
    policies and the API roles lose all rights. Safe to run on every start.
    """
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as connection:
        roles = {
            row[0]
            for row in connection.execute(
                text("select rolname from pg_roles where rolname in ('anon', 'authenticated')")
            )
        }
        for table in tables:
            connection.execute(text(f'alter table "{table}" enable row level security'))
            if roles:
                names = ", ".join(sorted(roles))
                connection.execute(text(f'revoke all on "{table}" from {names}'))
