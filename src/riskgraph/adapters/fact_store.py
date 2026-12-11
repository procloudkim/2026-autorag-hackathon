"""DuckDB reader for the fact tables."""

from pathlib import Path

QUERIES = Path(__file__).resolve().parents[3] / "db/duckdb/queries"


def reader(database: Path, name: str):
    """One saved query as a function of its named parameters, returning rows as dicts."""
    import duckdb

    query = (QUERIES / f"{name}.sql").read_text(encoding="utf-8")

    def read(**parameters) -> list[dict]:
        with duckdb.connect(str(database), read_only=True) as connection:
            cursor = connection.execute(query, parameters)
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, values)) for values in cursor.fetchall()]

    return read


def live_facts(database: Path):
    """(company, item, day, form, row_key, column) -> facts still standing on that day, newest filing first."""
    return reader(database, "fact_asof")


def catalog(database: Path):
    """(company, day) -> the items a question about that company may be connected to."""
    return reader(database, "fact_catalog")
