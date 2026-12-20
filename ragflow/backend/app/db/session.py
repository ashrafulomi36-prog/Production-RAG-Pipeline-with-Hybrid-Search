from pathlib import Path

from sqlalchemy import Engine, create_engine, event, make_url


def build_engine(url: str, *, serverless: bool = False) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        options: dict = {"pool_pre_ping": True, "hide_parameters": True}
        if parsed.drivername.startswith("postgresql+psycopg"):
            # Supabase's pooler (transaction mode) does not keep prepared statements.
            options["connect_args"] = {"prepare_threshold": None}
        if serverless:
            # A few warm connections per instance; the instance may be frozen between requests.
            options.update(pool_size=2, max_overflow=2, pool_recycle=120)
        return create_engine(url, **options)

    if parsed.database and parsed.database != ":memory:":
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": 30},
        hide_parameters=True,  # keeps document text out of error messages and logs
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record) -> None:  # SQLite leaves them off
        connection.execute("PRAGMA foreign_keys=ON")

    return engine
