"""Compute the meaning vectors of the item names in the fact store, once. No network and no paid model.

    .venv/bin/python -B db/scripts/item_vectors.py .scratch/bench/facts.duckdb

An interrupted run goes on where it stopped, and a run after a new build adds only the new names. The vectors stay in a
local file next to the store: some names in it are those of people, as in the filings."""

import argparse
import sys
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from riskgraph.adapters import item_meaning  # noqa: E402
from riskgraph.domain.fact_route import label  # noqa: E402

KEYS = ("base_form", "item_path", "row_key", "column_name")


def sql(name: str) -> str:
    return (ROOT / "db/duckdb" / name).read_text(encoding="utf-8")


def item_names(store: Path) -> list[str]:
    import duckdb

    with duckdb.connect(str(store), read_only=True) as facts:
        return sorted({label(dict(zip(KEYS, row))) for row in facts.execute(sql("queries/item_names.sql")).fetchall()})


def covered(store: Path) -> bool:
    """Whether every question about this store is compared by meaning: a name without a vector leaves its company to the letters."""
    return item_meaning.nearness(store)("매출액", item_names(store)) is not None


def embedded(names: list[str]) -> list[tuple[str, list[float]]]:
    return list(zip(names, item_meaning.embed(names)))


def compute(store: Path, processes: int) -> int:
    """How many names got a vector. The model uses one thread, so the work is shared by processes."""
    import duckdb

    stored, insert = sql("queries/item_vector_stage.sql").strip().rstrip(";").split(";")
    with duckdb.connect(str(item_meaning.vector_file(store))) as vectors:
        vectors.execute(sql("migrations/fact_004_item_vectors.sql"))
        known = {name for name, in vectors.execute(stored).fetchall()}
        missing = [name for name in item_names(store) if name not in known]
        parts = [missing[start:start + 64] for start in range(0, len(missing), 64)]
        if processes and parts:
            item_meaning.model()  # loaded before the processes start, so that they share its memory
        pool = get_context("fork").Pool(processes) if processes and parts else None
        for number, part in enumerate((pool.imap_unordered if pool else map)(embedded, parts), 1):
            vectors.executemany(insert, part)
            print(f"{min(number * 64, len(missing))} of {len(missing)}", file=sys.stderr)
        if pool:
            pool.terminate()
    return len(missing)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("store", type=Path)
    parser.add_argument("--processes", type=int, default=8)
    args = parser.parse_args()
    print(compute(args.store, args.processes), item_meaning.vector_file(args.store))


if __name__ == "__main__":
    main()
