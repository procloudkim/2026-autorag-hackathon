"""Read in the filings themselves how large the decisions and events of the public lookup are (ADR 4003.13).

    .venv/bin/python -B db/scripts/filing_sizes.py fetch --most 12000     # saves the bodies that are missing
    .venv/bin/python -B db/scripts/filing_sizes.py fill                   # writes their sizes and the terms into deploy/history/data.json

A body is asked for once and kept in .scratch/filing-sizes/raw. OpenDART limits the requests of one key per day, and the daily
refresh of the public page uses the same key, so --most says how many of them this run may use.
"""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import http.client
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import bench_corpus  # noqa: E402
from disclosure_index import private_key  # noqa: E402
from fact_build import tables  # noqa: E402

from riskgraph.domain.disclosure_history import TERMS, with_size  # noqa: E402
from riskgraph.domain.filing_size import RULES, size_of  # noqa: E402
from riskgraph.domain.table_facts import read_table  # noqa: E402

HISTORIES = ROOT / "deploy/history/data.json"
SAVED = ROOT / ".scratch/filing-sizes/raw", ROOT / ".scratch/bench/corpus-b/raw", ROOT / ".scratch/old-names/raw"
NO_SUCH_FILE = "014"  # OpenDART's status for a filing it lists but does not hand out


def saved_body(receipt: str) -> Path | None:
    return next((path for folder in SAVED if (path := folder / f"{receipt}.zip").is_file()), None)


def missing(events: list[list]) -> list[str]:
    """The receipt numbers of the filings that should state a size and whose body is neither saved nor known to be absent.

    The rarest kinds come first, in case a day's requests do not reach them all, and the newest first within a kind."""
    wanted = [event for event in events if event[1] in RULES and not saved_body(event[3]) and not (SAVED[0] / f"{event[3]}.absent").is_file()]
    kinds = Counter(event[1] for event in wanted)
    return [event[3] for event in sorted(wanted, key=lambda event: (kinds[event[1]], event[1], -int(event[3])))]


def fetch(receipts: list[str], get, workers: int = 4) -> Counter:
    """Save each body. A dropped connection is counted and left for the next run; the daily limit ends this one."""
    outcome, stop = Counter(), []

    def one(receipt: str) -> str:
        if stop:
            return "not_asked"
        try:
            status = bench_corpus.fetch([{"receipt_no": receipt}], SAVED[0], get)[receipt]["status"]
        except (OSError, http.client.HTTPException):
            time.sleep(3)
            return "dropped"
        if status == NO_SUCH_FILE:
            (SAVED[0] / f"{receipt}.absent").touch()
        elif status != "ok":  # a limit, a closed service or a refused key: asking on would only be refused again
            stop.append(status)
        return status

    with ThreadPoolExecutor(workers) as pool:
        for done, status in enumerate(pool.map(one, receipts), 1):
            outcome[status] += 1
            if done % 500 == 0:
                print(done, "of", len(receipts), dict(outcome), flush=True)
    return outcome


def size_in(kind: str, title: str, archive: bytes) -> str:
    """The size that the tables of a filing body state."""
    return size_of(kind, title, [fact for number, table in enumerate(tables(archive)) for fact in read_table(table, number)])


def size_in_saved(filing: tuple[str, str, Path]) -> str:
    kind, title, body = filing
    return size_in(kind, title, body.read_bytes())


def fill(path: Path) -> None:
    """Write the size of every filing whose body is saved next to the present terms, and tell how many of each kind have one."""
    histories, report = {**json.loads(path.read_text(encoding="utf-8")), "kinds": TERMS}, {}
    events = [event for company in histories["companies"] for event in company["events"] if event[1] in RULES]
    read = [(event, body) for event in events if (body := saved_body(event[3]))]
    with ProcessPoolExecutor(8) as pool:
        for (event, _), size in zip(read, pool.map(size_in_saved, [(event[1], event[2], body) for event, body in read], chunksize=50)):
            event[:] = with_size(event, size)
    for kind, count in Counter(event[1] for event in events).most_common():
        report[kind] = {"filings": count, "read": sum(event[1] == kind for event, _ in read),
                        "with_size": sum(event[1] == kind and bool(event[4]) for event in events)}
    path.write_text(json.dumps(histories, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("fetch")
    collect.add_argument("--most", type=int, required=True, help="how many requests this run may use")
    commands.add_parser("fill")
    args = parser.parse_args()
    if args.command == "fill":
        return fill(HISTORIES)
    events = [event for company in json.loads(HISTORIES.read_text(encoding="utf-8"))["companies"] for event in company["events"]]
    SAVED[0].mkdir(parents=True, exist_ok=True)
    wanted = missing(events)
    print(len(wanted), "bodies are missing", flush=True)
    print(dict(fetch(wanted[:args.most], bench_corpus.official_get(private_key()))))


if __name__ == "__main__":
    main()
