"""DuckDB reader for the fact tables."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def live_facts(database: Path):
    """A lookup of (company, item, day) -> fact rows as dicts, newest filing first."""
    import duckdb

    query = (ROOT / "db/duckdb/queries/fact_asof.sql").read_text(encoding="utf-8")

    def find(company: str, item: str, day: str) -> list[dict]:
        with duckdb.connect(str(database), read_only=True) as connection:
            cursor = connection.execute(query, {"company": company, "item": item, "day": day})
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, values)) for values in cursor.fetchall()]

    return find
