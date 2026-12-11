"""Checks the source boundaries and runs the repository tests and read-only database probes."""
import ast
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {"neo4j", "duckdb", "streamlit", "fastapi", "httpx", "requests", "polars", "pyvis", "sqlalchemy"}
SQL_OR_CYPHER = re.compile(r"^\s*(?:SELECT\b.+\bFROM\b|INSERT\s+INTO\b|UPDATE\b.+\bSET\b|DELETE\s+FROM\b|MERGE\s*\(|MATCH\s*\(|CREATE\s+(?:TABLE\b|\())", re.I | re.S)


def violations(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    findings = []
    for node in ast.walk(tree):
        imports = [item.name for item in node.names] if isinstance(node, ast.Import) else (
            [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
        if "domain" in path.relative_to(ROOT).parts:
            for target in imports:
                if target.split(".")[0] in FORBIDDEN or {"adapters", "infrastructure", "presentation"} & set(target.split(".")):
                    findings.append(f"{path.relative_to(ROOT)}:{node.lineno} domain import {target}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {
            "execute", "executemany", "execute_query", "run", "sql"
        }:
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and SQL_OR_CYPHER.search(arg.value):
                    findings.append(f"{path.relative_to(ROOT)}:{node.lineno} move query to db/")
    return findings


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    findings = []
    for name in tracked:
        path = ROOT / name
        if path.suffix == ".py" and path.is_file() and path.relative_to(ROOT).parts[0] in {
            "src", "app", "riskgraph", "backend", "frontend", "db", "etl", "ingestion", "pipeline", "pipelines"
        }:
            findings.extend(violations(path))
    if findings:
        raise SystemExit("\n".join(findings))
    if "--static" in sys.argv[1:]:
        return
    for args in [["-m", "pytest", "-q", "-p", "no:cacheprovider"],
                 ["db/scripts/smoke.py", "duckdb"], ["db/scripts/smoke.py", "neo4j"]]:
        try:
            subprocess.run([sys.executable, "-B", *args], cwd=ROOT, check=True)
        except subprocess.CalledProcessError:
            if args[-1] == "neo4j":
                # A stopped container looks the same as a missing one, and it does not come back when Docker restarts.
                print("Neo4j did not answer. Start it with `docker compose up -d neo4j`, wait for it to be healthy, and rerun.",
                      file=sys.stderr)
            raise


if __name__ == "__main__":
    main()
