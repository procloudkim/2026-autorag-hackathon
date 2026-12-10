"""Run a read-only smoke query with the local RiskGraph database stack."""

import argparse
from pathlib import Path
import sys


DB_DIR = Path(__file__).resolve().parents[1]


def duckdb_check():
    import duckdb

    sql = (DB_DIR / "duckdb/queries/smoke.sql").read_text()
    with duckdb.connect(":memory:") as connection:
        version, result = connection.execute(sql, [41]).fetchone()
    if not version or result != 42:
        raise ValueError("unexpected DuckDB result")
    return f"engine=DuckDB version={version} result={result}"


def neo4j_check(auth):
    from neo4j import GraphDatabase, Query, RoutingControl

    cypher = (DB_DIR / "neo4j/queries/smoke.cypher").read_text()
    with GraphDatabase.driver(
        "bolt://127.0.0.1:7687",
        auth=auth,
        connection_timeout=3,
        connection_acquisition_timeout=5,
        max_transaction_retry_time=0,
    ) as driver:
        records, _, _ = driver.execute_query(
            Query(cypher, timeout=5),
            {"component": "Neo4j Kernel", "probe": 41},
            database_="neo4j",
            routing_=RoutingControl.READ,
        )
    (row,) = records
    engine, version, edition, result = row.values()
    if (engine, edition, result) != ("Neo4j Kernel", "community", 42) or not version:
        raise ValueError("unexpected Neo4j result")
    return f"engine=Neo4j version={version} edition={edition} result={result}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=("duckdb", "neo4j"))
    engine = parser.parse_args().engine

    if engine == "neo4j":
        try:
            user, password = (Path.home() / ".config/riskgraph/neo4j-auth").read_text().rstrip("\r\n").split("/", 1)
            if not user or not password:
                raise ValueError("empty credential")
        except (OSError, ValueError):
            print("FAIL neo4j: credentials unavailable or invalid", file=sys.stderr)
            return 1

    try:
        details = duckdb_check() if engine == "duckdb" else neo4j_check((user, password))
    except Exception as error:
        # Database exception messages may contain connection or authentication details.
        print(f"FAIL {engine}: {type(error).__name__}", file=sys.stderr)
        return 1
    print(f"PASS {engine}: {details}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
