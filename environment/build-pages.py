"""Assemble only reviewed public assets for GitHub Pages. No network or credentials."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "db/scripts"))
import history_refresh  # noqa: E402

POLICY = runpy.run_path(str(ROOT / "environment/release-publisher.py"))
HISTORY = ("index.html", "style.css", "app.js", "history.mjs", "comparison.svg", "data.json")


def validate_history(raw):
    """The refresh may append disclosures, never new public fields or private datasets."""
    base = json.loads((ROOT / "deploy/history/data.json").read_bytes())
    try:
        data = json.loads(raw)
        if set(data) != {"period", "companies", "kinds"} or data["kinds"] != base["kinds"]:
            raise ValueError
        start, end = map(date.fromisoformat, data["period"])
        for company in data["companies"]:
            if (set(company) - {"old"} != {"name", "market", "stock_code", "events"}
                    or not re.fullmatch("[A-Z0-9]{6}", company["stock_code"])
                    or company["market"] not in {"K", "Y", "E", "N"}
                    or not isinstance(company["name"], str) or not company["name"].strip()):
                raise ValueError
            if "old" in company and not (isinstance(company["old"], list) and company["old"]):
                raise ValueError
            for name, day in company.get("old", ()):
                if (not isinstance(name, str) or not name.strip() or name == company["name"]
                        or not start <= date.fromisoformat(day) <= end):
                    raise ValueError
            for day, kind, title, receipt, size, followup in company["events"]:
                if (not start <= date.fromisoformat(day) <= end or kind not in data["kinds"]
                        or not re.fullmatch("[0-9]{14}", receipt) or not isinstance(title, str)
                        or not isinstance(size, str) or followup not in (0, 1)):
                    raise ValueError
        history_refresh.checked(base, data)
    except (ValueError, KeyError, TypeError):
        raise SystemExit("invalid public history format") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for this release")
    parser.add_argument("--history", type=Path, help="refreshed public DART history")
    args = parser.parse_args()
    sources = {p: p.removeprefix("docs/") for p in POLICY["APPROVED_DEMO"]}
    sources.update({f"deploy/history/{name}": f"history/{name}" for name in HISTORY})
    bundle = {}
    for name, target in sources.items():
        source = ROOT / name
        if target == "history/data.json" and args.history:
            source = args.history.absolute()
        if source.resolve() != source or not source.is_file():
            raise SystemExit(f"missing file or symbolic link: {name}")
        raw = source.read_bytes()
        POLICY["validate_blob"](name, raw)
        if target == "history/data.json":
            validate_history(raw)
        bundle[target] = raw
    args.output.mkdir(parents=True, exist_ok=False)
    for name, raw in bundle.items():
        output = args.output / name
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(raw)
    print(f"Pages: {len(bundle)} files")


if __name__ == "__main__":
    main()
