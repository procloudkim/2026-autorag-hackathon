"""Measure the fact lookup: questions made from the database, corrections over time, and Set A numbers."""

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from item_vectors import covered  # noqa: E402
from riskgraph.adapters.fact_store import catalog, reader, standing_facts  # noqa: E402
from riskgraph.adapters.item_meaning import nearness  # noqa: E402
from riskgraph.application.fact_lookup import SHOWN, answer, as_of  # noqa: E402
from riskgraph.domain.table_facts import correction_text_matches  # noqa: E402

DATABASE = ROOT / ".scratch/bench/facts.duckdb"
SET_A = ROOT / "db/seed/bench/set-a-facts.json"
ITEM_QUESTIONS = ROOT / "db/seed/bench/item-questions.json"
KEYS = ("base_form", "item_path", "row_key", "column_name")


def identity(fact: dict) -> str:
    return "/".join(str(fact[key]) for key in ("document_id", *KEYS, "value_text"))


def generated(database: Path, size: int, reworded: dict[str, str] | None = None, choose=None, near=None) -> dict:
    """Ask for sampled facts on their own day: by their own labels (a ceiling), or in reworded questions."""
    items, facts = catalog(database), standing_facts(database)
    counts = dict.fromkeys(("questions", "top1", "top3", "value_correct", "single_value", "unanswered"), 0)
    for fact in reader(database, "fact_eval_sample")(size=size):
        parts = [fact["item_path"].split(" > ")[-1], fact["row_key"], fact["column_name"]]
        question = f"{fact['company']}의 {fact['base_form']}에서 {' '.join(part for part in parts if part)} 값은 무엇인가요?"
        if reworded is not None:
            if identity(fact) not in reworded:
                continue
            question = reworded[identity(fact)]
        ranked = answer(items, facts, fact["company"], question, str(fact["published_at"]), choose, near=near)
        same = [all(entry[key] == fact[key] for key in KEYS) for entry, _ in ranked]
        values = ranked[0][1] if same[:1] == [True] else []
        correct = any(value["document_id"] == fact["document_id"] and value["value_text"] == fact["value_text"] for value in values)
        counts["questions"] += 1
        counts["top1"] += same[:1] == [True]
        counts["top3"] += any(same)
        counts["value_correct"] += correct
        counts["single_value"] += correct and len(values) == 1
        counts["unanswered"] += not ranked
    return counts


def everyday(database: Path, questions: list[dict], near=None) -> dict:
    """Is the item that an everyday question means the first one, and is it among those the number screen shows?"""
    items, counts = catalog(database), {"questions": len(questions), "first": 0, "shown": 0}
    for asked in questions:
        ranked = answer(items, lambda **_: [], asked["company"], asked["question"], asked["as_of"], top=SHOWN, near=near)
        same = [all(entry[key] == asked[key] for key in KEYS) for entry, _ in ranked]
        counts["first"] += same[:1] == [True]
        counts["shown"] += any(same)
    return counts


def over_time(database: Path) -> dict:
    """The day before a correction the original value answers; from its day on, only the corrected one."""
    facts, counts = standing_facts(database), {"pairs": 0, "before_correct": 0, "after_correct": 0}
    for pair in reader(database, "fact_eval_pairs")():
        def standing(day):
            return {(value["document_id"], value["value_text"])
                    for company in {pair["original_company"], pair["company"]}
                    for value in as_of(facts, company, pair["item_path"], str(day), pair["base_form"])}
        before, after = standing(pair["corrected_on"] - timedelta(days=1)), standing(pair["corrected_on"])
        original, corrected = (pair["original_id"], pair["original_text"]), (pair["correction_id"], pair["corrected_text"])
        counts["pairs"] += 1
        counts["before_correct"] += original in before and corrected not in before
        counts["after_correct"] += corrected in after and original not in after
    return counts


def links(database: Path) -> dict:
    """Compare 정정전 to the previous loaded body. Missing versions or abridged text can also differ."""
    counts = {"comparable": 0, "agree": 0}
    for row in reader(database, "fact_eval_links")():
        typed = row["stated_number"] is not None or row["stated_day"] is not None
        counts["comparable"] += 1
        counts["agree"] += ((row["stated_number"], row["stated_day"]) == (row["earlier_number"], row["earlier_day"]) if typed
                            else correction_text_matches(row["stated_before"], row["earlier_text"]))
    return counts


def title_agreement(database: Path) -> dict:
    """Of the filings whose title says a behaviour, how many did the body rules also turn into a 행동 사례?

    The comparison counts 행동 공시 by title alone; this shows how far a title is backed by a readable body."""
    from riskgraph.domain.watch_events import behaviour_filing

    counts: dict[str, dict[str, int]] = {}
    for row in reader(database, "fact_title_cases")():
        kind = behaviour_filing(row["form"])
        if kind:
            entry = counts.setdefault(kind, {"titles": 0, "with_case": 0})
            entry["titles"] += 1
            entry["with_case"] += kind in (row["behaviours"] or "").split(",")
    return dict(sorted(counts.items()))


def set_a(database: Path, expected: list[dict]) -> list[dict]:
    """Set A number questions the database can answer, checked against the written answer."""
    facts, results = standing_facts(database), []
    for item in expected:
        found = as_of(facts, item["company"], item["item"], item["as_of"])
        values = [value["value_number"] for value in found]
        decisions = [value["decision"] for value in found]
        flags = [bool(value["check_note"]) for value in found]
        expected = "qualified" if item["flagged"] else "supported"
        reported = [None if v is None else int(v) if v == int(v) else str(v) for v in values]
        results.append({"id": item["id"], "values": reported,
                        "source": [value["document_id"] for value in found], "decisions": decisions,
                        "passed": values == [item["expected"]] and flags == [item["flagged"]] and decisions == [expected]})
    return results


def reword(database: Path, size: int, cache: Path) -> dict[str, str]:
    """Reworded questions for the first sampled facts, asked of the model once and kept (paid, a few cents)."""
    from riskgraph.adapters.openai_proposal import rephrase
    from riskgraph.adapters.qwen import read_private

    saved = json.loads(cache.read_text(encoding="utf-8")) if cache.is_file() else {}
    sample = reader(database, "fact_eval_sample")(size=size)
    missing = [fact for fact in sample if identity(fact) not in saved]
    key = read_private(Path.home() / ".config/riskgraph/openai.key").strip() if missing else None
    for start in range(0, len(missing), 25):
        batch = missing[start:start + 25]
        items = [{"id": str(number), "company": fact["company"], "form": fact["base_form"],
                  "labels": [part for part in (fact["item_path"], fact["row_key"], fact["column_name"]) if part]}
                 for number, fact in enumerate(batch)]
        questions, usage = rephrase(key, items)
        print(json.dumps(usage), file=sys.stderr)
        for number, question in (questions or {}).items():
            saved[identity(batch[int(number)])] = question
        cache.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    return {identity(fact): saved[identity(fact)] for fact in sample if identity(fact) in saved}


def model_chooser(cache: Path):
    """Let the model pick a candidate by number; answers are kept so a rerun costs nothing (paid on first use)."""
    from hashlib import sha256

    from riskgraph.adapters.openai_proposal import pick
    from riskgraph.adapters.qwen import read_private
    from riskgraph.domain.fact_route import label

    saved = json.loads(cache.read_text(encoding="utf-8")) if cache.is_file() else {}
    key = read_private(Path.home() / ".config/riskgraph/openai.key").strip()

    def choose(question: str, candidates: list[dict]) -> int | None:
        labels = [label(entry) for entry in candidates]
        asked = sha256(json.dumps([question, labels], ensure_ascii=False).encode()).hexdigest()
        if asked not in saved:
            position, usage = pick(key, question, labels)
            if usage.get("http_status") != 200:
                return None  # a failed call is asked again next time instead of being kept as "none"
            saved[asked] = position
            cache.write_text(json.dumps(saved), encoding="utf-8")
        return saved[asked]

    return choose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=300)
    parser.add_argument("--reworded", type=int, default=0, help="also ask this many questions in model-reworded form")
    parser.add_argument("--record", action="store_true", help="keep this run under docs/benchmark/runs/")
    parser.add_argument("--pick", action="store_true", help="also let the model pick among thirty candidates (paid)")
    args = parser.parse_args()
    near, everyday_questions = nearness(DATABASE), json.loads(ITEM_QUESTIONS.read_text(encoding="utf-8"))
    report = {"run": "fact-eval",
              "by_meaning": covered(DATABASE),  # False: some or all questions were compared by letters alone
              "generated": generated(DATABASE, args.size, near=near),
              "everyday": {part: everyday(DATABASE, [asked for asked in everyday_questions if asked["part"] == part], near)
                           for part in ("look", "decide")},
              "over_time": over_time(DATABASE),
              "links": links(DATABASE),
              "title_agreement": title_agreement(DATABASE),
              "set_a": set_a(DATABASE, json.loads(SET_A.read_text(encoding="utf-8")))}
    if args.reworded:
        questions = reword(DATABASE, args.reworded, ROOT / ".scratch/bench/reworded-questions.json")
        report["reworded"] = generated(DATABASE, args.reworded, questions, near=near)
        if args.pick:
            report["reworded_picked"] = generated(DATABASE, args.reworded, questions,
                                                  model_chooser(ROOT / ".scratch/bench/picks.json"))
    print(json.dumps(report, ensure_ascii=False))
    if args.record:  # a tracked run record is a decision, not a side effect of every run
        target = ROOT / f"docs/benchmark/runs/{datetime.now(UTC):%Y%m%dT%H%M%SZ}-fact-eval.json"
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(target)


if __name__ == "__main__":
    main()
