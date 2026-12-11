import re

from gridwatch import db


def test_every_table_gets_row_level_security():
    """A new table must be added to db.TABLES, or Supabase's public API can read and write it."""
    created = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", db.SCHEMA))
    secured = set(re.findall(r"ALTER TABLE (\w+) ENABLE ROW LEVEL SECURITY", db.SCHEMA))
    assert created == set(db.TABLES) == secured


def test_schema_turns_on_row_level_security(conn):
    rows = conn.execute(
        "SELECT relname, relrowsecurity FROM pg_class "
        "WHERE relname = ANY(%s) AND pg_table_is_visible(oid)", (list(db.TABLES),)).fetchall()
    assert dict(rows) == {t: True for t in db.TABLES}
