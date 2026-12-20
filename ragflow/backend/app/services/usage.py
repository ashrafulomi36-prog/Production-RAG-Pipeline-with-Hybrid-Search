"""Daily per-user quotas for the actions that cost something (uploads, Groq calls)."""

import threading
from datetime import datetime, timezone

from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.db.tables import UsageCounter


class UsageService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._lock = threading.Lock()  # one backend process

    def consume(self, owner_id: str, kind: str, limit: int) -> None:
        """Count one use, or raise 429 when today's quota is spent."""
        day = datetime.now(timezone.utc).date().isoformat()
        with self._lock, self._session_factory() as session:
            row = session.get(UsageCounter, (owner_id, kind, day))
            if row is None:
                if limit < 1:
                    raise _exceeded(kind)
                session.add(UsageCounter(owner_id=owner_id, kind=kind, day=day, count=1))
            elif row.count >= limit:
                raise _exceeded(kind)
            else:
                row.count += 1
            session.commit()


def _exceeded(kind: str) -> AppError:
    return AppError(
        429, "quota_exceeded", f"Today's {kind} limit is used up. It resets at midnight UTC."
    )
