"""The chat-history migration, run on a real PostgreSQL with Supabase's roles imitated.

The browser reads these tables directly, so Row Level Security is the only wall between
users. This proves the wall holds. Skipped when ``pgserver`` (a PostgreSQL for tests) is
not installed: ``pip install pgserver psycopg2-binary``.
"""

import logging
import uuid
from pathlib import Path

import pytest

pgserver = pytest.importorskip("pgserver")
psycopg2 = pytest.importorskip("psycopg2")
from psycopg2 import errors  # noqa: E402

logging.getLogger("pgserver").setLevel(logging.CRITICAL)  # its shutdown logging is noisy

MIGRATION = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "20261217000000_chat_history.sql"
A, B = str(uuid.uuid4()), str(uuid.uuid4())

# What Supabase provides before any migration runs.
SUPABASE = """
create schema auth;
create table auth.users (id uuid primary key);
create function auth.uid() returns uuid language sql stable as
  $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
create role anon nologin; create role authenticated nologin;
grant usage on schema auth, public to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;
grant select on auth.users to authenticated;
"""


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")
    admin = psycopg2.connect(server.get_uri())
    admin.autocommit = True
    cursor = admin.cursor()
    cursor.execute(SUPABASE)
    cursor.execute(MIGRATION.read_text())
    cursor.execute(MIGRATION.read_text())  # safe to run twice
    cursor.execute("insert into auth.users values (%s), (%s)", (A, B))
    yield server.get_uri()
    admin.close()


class Session:
    """One request: a role plus the token subject, like PostgREST sets them."""

    def __init__(self, uri: str, role: str, user: str | None):
        self.connection = psycopg2.connect(uri)
        self.connection.autocommit = True
        self.cursor = self.connection.cursor()
        self.cursor.execute(f"set role {role}")
        if user:
            self.cursor.execute("select set_config('request.jwt.claim.sub', %s, false)", (user,))

    def run(self, sql: str, args: tuple = ()):
        self.cursor.execute(sql, args)
        return self.cursor.fetchall() if self.cursor.description else self.cursor.rowcount

    def close(self):
        self.connection.close()


@pytest.fixture
def as_user(db):
    sessions = []

    def make(user: str | None, role: str = "authenticated") -> Session:
        sessions.append(Session(db, role, user))
        return sessions[-1]

    yield make
    for session in sessions:
        session.close()


def start_chat(session: Session, title: str = "Refund policy") -> str:
    return session.run("insert into conversations (title) values (%s) returning id", (title,))[0][0]


def add_turn(session: Session, conversation: str, question: str = "How long are refunds?") -> None:
    session.run(
        "insert into chat_turns (conversation_id, question, response) values (%s, %s, %s::jsonb)",
        (conversation, question, '{"answered": true, "answer": "30 days [1]"}'),
    )


def test_owner_is_taken_from_the_token_and_the_owner_can_read_back(as_user):
    a = as_user(A)
    chat = start_chat(a)
    add_turn(a, chat)
    assert a.run("select user_id::text from conversations where id = %s", (chat,)) == [(A,)]
    assert a.run("select count(*) from chat_turns where conversation_id = %s", (chat,)) == [(1,)]


def test_another_user_sees_nothing_and_changes_nothing(as_user):
    a, b = as_user(A), as_user(B)
    chat = start_chat(a, "Private")
    add_turn(a, chat)

    assert b.run("select count(*) from conversations where id = %s", (chat,)) == [(0,)]
    assert b.run("select count(*) from chat_turns where conversation_id = %s", (chat,)) == [(0,)]
    assert b.run("update conversations set title = 'hacked' where id = %s", (chat,)) == 0
    assert b.run("delete from conversations where id = %s", (chat,)) == 0
    assert b.run("delete from chat_turns where conversation_id = %s", (chat,)) == 0
    assert a.run("select title from conversations where id = %s", (chat,)) == [("Private",)]


def test_nobody_can_write_into_or_as_someone_else(as_user):
    a, b = as_user(A), as_user(B)
    chat = start_chat(a)
    with pytest.raises(errors.InsufficientPrivilege):  # B writing a turn into A's chat
        add_turn(b, chat)
    with pytest.raises(errors.InsufficientPrivilege):  # claiming another user's id
        b.run("insert into conversations (user_id, title) values (%s, 'x')", (A,))
    with pytest.raises(errors.InsufficientPrivilege):  # moving a chat to another user
        a.run("update conversations set user_id = %s where id = %s", (B, chat))
    with pytest.raises(errors.InsufficientPrivilege):  # a turn that names another user
        a.run(
            "insert into chat_turns (conversation_id, user_id, question, response) values (%s, %s, 'q', '{}')",
            (chat, B),
        )


def test_signed_out_visitors_have_no_access_at_all(as_user):
    anonymous = as_user(None, role="anon")
    with pytest.raises(errors.InsufficientPrivilege):
        anonymous.run("select * from conversations")
    with pytest.raises(errors.InsufficientPrivilege):
        anonymous.run("insert into conversations (title) values ('x')")
    # A token-less request with the authenticated role cannot create an ownerless row either.
    nobody = as_user(None)
    with pytest.raises(errors.InsufficientPrivilege):
        nobody.run("insert into conversations (title) values ('x')")
    assert nobody.run("select count(*) from conversations") == [(0,)]


def test_recent_chats_sort_by_activity_and_a_new_turn_bumps_the_chat(as_user):
    a = as_user(A)
    old, new = start_chat(a, "Older"), start_chat(a, "Newer")
    add_turn(a, old)  # activity in the older chat moves it to the top
    ids = [row[0] for row in a.run(
        "select id from conversations where id in (%s, %s) order by pinned desc, updated_at desc", (old, new))]
    assert ids[0] == old


def test_pinned_chats_come_first_and_titles_are_validated(as_user):
    a = as_user(A)
    plain, pinned = start_chat(a, "Plain"), start_chat(a, "Pinned")
    a.run("update conversations set pinned = true where id = %s", (pinned,))
    top = a.run("select id from conversations where id in (%s, %s) order by pinned desc, updated_at desc", (plain, pinned))
    assert top[0][0] == pinned
    with pytest.raises(errors.CheckViolation):
        a.run("insert into conversations (title) values ('')")
    with pytest.raises(errors.CheckViolation):
        a.run("insert into conversations (title) values (%s)", ("x" * 121,))


def test_deleting_a_chat_deletes_its_turns(as_user):
    a = as_user(A)
    chat = start_chat(a)
    add_turn(a, chat)
    assert a.run("delete from conversations where id = %s", (chat,)) == 1
    assert a.run("select count(*) from chat_turns where conversation_id = %s", (chat,)) == [(0,)]
