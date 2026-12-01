"""
Tiny automatic schema upgrade, run at startup after create_all().

create_all() only creates MISSING TABLES; it never adds a column to a table that
already exists. So when a release adds a column (priority_category, date_of_birth,
gender, ...) an older fyp595.db made the first signup crash with a 500. This adds
any missing columns as nullable so an existing database keeps working, instead of
asking the user to delete it. Not a full migration tool (no renames/drops) —
use Alembic for that in production.
"""
import logging
from sqlalchemy import inspect, text

log = logging.getLogger("db_migrate")


def ensure_columns(engine, metadata) -> list:
    added = []
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing or col.primary_key:
                    continue
                try:
                    ddl = col.type.compile(dialect=engine.dialect)
                except Exception:  # exotic type on this dialect — leave it to a real migration
                    log.warning("cannot auto-add %s.%s", table.name, col.name)
                    continue
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}'))
                added.append(f"{table.name}.{col.name}")
    if added:
        log.info("schema upgrade: added columns %s", ", ".join(added))
    return added
