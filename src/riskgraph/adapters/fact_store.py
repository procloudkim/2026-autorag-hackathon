"""DuckDB reader for the fact tables."""

from pathlib import Path

from riskgraph.domain.filing import latest_reports

QUERIES = Path(__file__).resolve().parents[3] / "db/duckdb/queries"


def reader(database: Path, name: str):
    """One saved query as a function of its named parameters, returning rows as dicts."""
    import duckdb

    query = (QUERIES / f"{name}.sql").read_text(encoding="utf-8")
    if name in ("fact_asof", "fact_catalog"):
        query = (QUERIES / "fact_scope.sql").read_text(encoding="utf-8") + query

    def read(**parameters) -> list[dict]:
        with duckdb.connect(str(database), read_only=True) as connection:
            cursor = connection.execute(query, parameters)
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, values)) for values in cursor.fetchall()]

    return read


def standing_facts(database: Path):
    """Read each pair of bodies once. A missing item still marks the date of a new report."""
    read = reader(database, "fact_asof")

    def rows(**parameters):
        found = []
        for document in read(**parameters):
            requested = document.pop("requested")
            found.extend({**document, **cell} for cell in requested or [{"item_path": None}])
        return found

    return rows


def catalog(database: Path):
    """(company, day) -> the items a question about that company may be connected to."""
    read = reader(database, "fact_catalog")
    keys = ("base_form", "item_path", "row_key", "column_name")

    def items(**parameters):
        found = {}
        for row in latest_reports(read(**parameters)):
            kinds = found.setdefault(tuple(row[key] for key in keys), {"has_number": False, "has_day": False})
            for kind in kinds:  # one filing may leave empty what another one states
                kinds[kind] |= row[kind]
        return [dict(zip(keys, place), **found[place]) for place in sorted(found, key=lambda p: [(v is None, v) for v in p])]

    return items


def behavior_cases(database: Path):
    """(day) -> the 행동 사례 that could be known on that day."""
    return reader(database, "fact_cases_asof")
