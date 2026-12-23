"""Retrieval benchmark on the active snapshot: check the question set, export a review sheet, run the arms."""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from riskgraph.application.workspace import eligible_evidence  # noqa: E402
from riskgraph.domain.retrieval_eval import (  # noqa: E402
    Chunk,
    bigrams,
    bm25,
    contiguous_texts,
    covered,
    eligible,
    precision_counts,
    recall,
    reciprocal_rank,
    rrf,
    words,
)

WINDOW = re.compile(r"^(.*-e\d+-[0-9a-f]{12})-\d+$")
TITLE = "INDEX-TITLE"
EMBEDDING_REVISION = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
DECISIONS = {"승인": "verified", "ㅇ": "verified", "o": "verified", "수정": "edited", "ㅅ": "edited",
             "기각": "rejected", "ㄱ": "rejected", "x": "rejected"}
SHEET_COLUMNS = ["번호", "유형", "기업", "기준일", "질문", "기대 답", "근거", "원문 링크", "판정", "고친 질문", "고친 답", "메모"]


def _iso_day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("expected a YYYY-MM-DD publication or cutoff date")


def corpus(library):
    """Pieces as stored today, plus one 'company/form/date' line per document for the header layout."""
    headers = {(item.document_id, item.published_at): item.quote for item in library if TITLE in item.evidence_id}
    pieces = []
    seen = set()
    for item in library:
        _iso_day(item.published_at)
        if not item.evidence_id or item.evidence_id in seen:
            raise ValueError("missing or duplicate evidence ID")
        seen.add(item.evidence_id)
        window = WINDOW.match(item.evidence_id)
        headers.setdefault((item.document_id, item.published_at), f"{item.title}/{item.published_at}")
        start = item.original_start if window else None
        if start is not None and item.original_end is not None and item.original_end != start + len(item.quote):
            start = None
        pieces.append(Chunk(item.evidence_id, item.document_id, window.group(1) if window else item.evidence_id,
                            start, item.quote, item.published_at, item.original_sha256, item.source_page))
    return pieces, headers


def index_texts(pieces, headers, layout):
    """P is the product layout. H writes the document line on every piece and drops title-only pieces."""
    if layout == "P":
        return {piece.id: piece.text for piece in pieces}
    return {piece.id: f"{headers[piece.document_id, piece.published_at]}\n{piece.text}" for piece in pieces if TITLE not in piece.id}


def needs(item):
    return [[(alternative["document_id"], alternative["quote"]) for alternative in need] for need in item["gold"]]


def _text_fields(record, fields):
    return isinstance(record, dict) and set(record) == fields and all(isinstance(v, str) and v.strip() for v in record.values())


def load_suite(folder, snapshot):
    """Use only the retrieval fields in the local DATA-05 assessment."""
    manifest = json.loads((folder / "suite.json").read_bytes())
    if manifest["snapshot"] != snapshot:
        raise ValueError("suite snapshot differs from the active corpus")

    def read(name):
        data = (folder / f"{name}.jsonl").read_bytes()
        if sha256(data).hexdigest() != manifest[f"{name}_sha256"]:
            raise ValueError(f"{name} changed since the suite was pinned")
        rows = list(map(json.loads, data.splitlines()))
        if not all(isinstance(r, dict) and isinstance(r.get("id"), str) for r in rows):
            raise ValueError(f"missing {name} ID")
        records = {r["id"]: r for r in rows}
        if len(rows) != 30 or len(records) != len(rows):
            raise ValueError(f"{name} must contain 30 unique IDs")
        return records

    questions, references = read("questions"), read("expectations")
    if questions.keys() != references.keys():
        raise ValueError("questions and expectations have different IDs")
    if Counter(r.get("category") for r in references.values()) != {"core": 18, "control": 6, "insufficient": 6}:
        raise ValueError("unexpected question mix")
    items = []
    for key, q in questions.items():
        if not _text_fields(q, {"id", "company", "as_of", "question"}):
            raise ValueError("invalid question fields")
        _iso_day(q["as_of"])
        ref = references[key]
        abstain = ref["category"] == "insufficient"
        gold = ref.get("needs")
        if (ref.get("review") not in ("draft", "verified", "edited")
                or ref.get("decision") not in ("supported", "qualified", "abstain") or (ref["decision"] == "abstain") != abstain
                or not isinstance(gold, list) or bool(gold) == abstain or not all(isinstance(g, list) and g for g in gold)
                or not all(_text_fields(a, {"document_id", "quote"}) for group in gold for a in group)):
            raise ValueError(f"inconsistent evidence requirements for {key}")
        items.append({**q, "gold": gold, "review": {"status": ref["review"]}})
    return {**manifest, "items": items}


def validate(items, library):
    pieces, _ = corpus(library)
    by_document = {}
    for piece in pieces:
        by_document.setdefault(piece.document_id, []).append(piece)
    errors = []
    for item in items:
        allowed = eligible_evidence(library, item["company"], item["as_of"])[0] if item["company"] else by_document
        for document_id, quote in (alternative for need in needs(item) for alternative in need):
            document = by_document.get(document_id)
            if not document:
                errors.append(f"{item['id']}: unknown document {document_id}")
            elif not covered([(document_id, quote)], document):
                errors.append(f"{item['id']}: quote not found in {document_id}")
            elif not covered([(document_id, quote)], (p for p in document if eligible(p.published_at, item["as_of"]))):
                errors.append(f"{item['id']}: quote in {document_id} published after as_of {item['as_of']}")
            elif document_id not in allowed:
                errors.append(f"{item['id']}: {document_id} is outside the company scope")
    return errors


def _review_pairs(items, library):
    for item in items:
        if not item["gold"] or item["review"]["status"] == "rejected" or not item["company"]:
            continue
        _, eligible_spans = eligible_evidence(library, item["company"], item["as_of"])
        for span in eligible_spans.values():
            identity = [item["id"], item["company"], item["as_of"], item["question"],
                        span.evidence_id, span.published_at, span.original_sha256, span.quote]
            yield sha256(json.dumps(identity).encode()).hexdigest(), item, span


def review_pool(items, library):
    """Local-only view for judging the entire company pool without seeing retrieval results."""
    return [{"key": key, "company": q["company"], "as_of": q["as_of"], "question": q["question"],
             "published_at": span.published_at, "passage": span.quote}
            for key, q, span in sorted(_review_pairs(items, library), key=lambda pair: pair[0])]


def keyword_ranker():
    import duckdb

    database = duckdb.connect(":memory:")
    query = (ROOT / "db/duckdb/queries/dev03_keyword.sql").read_text(encoding="utf-8")

    def rank(question, texts, pool, *, with_scores=False):
        snippets = [{"evidence_id": piece_id, "content": texts[piece_id]} for piece_id in pool]
        terms = list(dict.fromkeys(re.findall(r"[0-9A-Za-z가-힣]+", question)))
        rows = database.execute(query, [snippets, terms, len(pool)]).fetchall() if pool else []
        return rows if with_scores else [row[0] for row in rows]
    return rank


def embedder(cache_path):
    """Qwen3-Embedding-0.6B on CPU at the pinned revision; vectors are cached by text so reruns are cheap."""
    import numpy as np
    import torch
    from sentence_transformers import SentenceTransformer

    snapshot = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-Embedding-0.6B/snapshots" / EMBEDDING_REVISION
    model = SentenceTransformer(str(snapshot), device="cpu", local_files_only=True, trust_remote_code=False,
                                model_kwargs={"dtype": torch.float32})
    cache = dict(np.load(cache_path)) if cache_path.is_file() else {}

    def embed(texts, query=False):
        keys = [sha256(f"{'q' if query else 'd'}\0{text}".encode()).hexdigest() for text in texts]
        missing = [(key, text) for key, text in zip(keys, texts) if key not in cache]
        for offset in range(0, len(missing), 256):  # save as we go: a full corpus takes hours on CPU
            batch = missing[offset:offset + 256]
            vectors = model.encode([text for _, text in batch], prompt_name="query" if query else None,
                                   batch_size=1, normalize_embeddings=True)
            cache.update((key, vector) for (key, _), vector in zip(batch, vectors))
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(cache_path, **cache)
        return np.stack([cache[key] for key in keys])
    return embed


def judgment_groups(items, library, judgments):
    if not isinstance(judgments.get("version"), str) or not judgments["version"].strip():
        raise ValueError("missing relevance review version")
    pairs = {key: (q["id"], span.evidence_id) for key, q, span in _review_pairs(items, library)}
    labels = {}
    for review in judgments["rows"]:
        if review.get("key") not in pairs:
            raise ValueError("duplicate or ineligible review key")
        if not isinstance(review.get("reason"), str) or not review["reason"].strip():
            raise ValueError("missing judgment reason")
        if "group" not in review or (review["group"] is not None and
                                    (not isinstance(review["group"], str) or not review["group"].strip())):
            raise ValueError("expected a support group or explicit null")
        qid, eid = pairs.pop(review["key"])
        labels.setdefault(qid, {})[eid] = review["group"]
    return labels


def add_precision(row, scored, labels):
    hits = pending = 0
    for item in scored:
        qid = item["id"]
        relevant, unknown = precision_counts(row["ranked"][qid], labels.get(qid, {}), 10)
        hits += relevant
        pending += unknown
    slots = 10 * len(scored)
    row["precision_counts"] = {"relevant": hits, "unknown": pending, "slots": slots}
    row["precision@10"] = hits / slots if slots and not pending else None
    row["precision_bounds@10"] = [hits / slots, (hits + pending) / slots] if slots else None


def _rank(question, texts, counts, keyword, embed):
    """The retrievers receive the question text and eligible passages, never a benchmark item."""
    pool = list(texts)
    results = {"keyword": keyword(question, texts, pool),
               "bm25_word": bm25(words(question), counts["bm25_word"], pool),
               "bm25_bigram": bm25(bigrams(question), counts["bm25_bigram"], pool)}
    if embed:
        dense = []
        if pool:
            similarity = embed(list(texts.values())) @ embed([question], query=True)[0]
            dense = [pool[i] for i in sorted(range(len(pool)), key=lambda i: (-similarity[i], pool[i]))]
        results["dense"] = dense
        results["hybrid"] = rrf([results["bm25_bigram"], dense])
    return results


def evaluate(items, library, ks=(4, 10), embed=None, judgments=None):
    """Every arm sees the same question, the same pool and the same as-of mask; gold never enters the pool."""
    if len({item["id"] for item in items}) != len(items):
        raise ValueError("duplicate question ID")
    pieces, headers = corpus(library)
    by_id = {piece.id: piece for piece in pieces}
    rejected = [item["id"] for item in items if item["review"]["status"] == "rejected"]
    active = [item for item in items if item["id"] not in rejected]
    labels = judgment_groups(active, library, judgments) if judgments is not None else {}
    keyword = keyword_ranker()
    rows = []
    for layout in ("P", "H"):
        texts = index_texts(pieces, headers, layout)
        counts = {"bm25_word": {i: Counter(words(t)) for i, t in texts.items()},
                  "bm25_bigram": {i: Counter(bigrams(t)) for i, t in texts.items()}}
        for scope in ("company", "open"):
            ranked = {arm: {} for arm in ["keyword", "bm25_word", "bm25_bigram"] + (["dense", "hybrid"] if embed else [])}
            asked = [item for item in active if scope == "open" or item["company"]]
            scored = [item for item in asked if item["gold"]]
            for item in asked:
                allowed = eligible_evidence(library, item["company"], item["as_of"])[1] if scope == "company" else by_id
                visible = {i: text for i, text in texts.items() if i in allowed and eligible(by_id[i].published_at, item["as_of"])}
                for arm, ids in _rank(item["question"], visible, counts, keyword, embed).items():
                    ranked[arm][item["id"]] = ids
            for arm, by_item in ranked.items():
                row = {"arm": arm, "layout": layout, "scope": scope, "n": len(scored), "requested": len(asked)}
                for k in ks:
                    row[f"recall@{k}"] = _mean(recall(needs(item), [by_id[i] for i in by_item[item["id"]]], k) for item in scored)
                row[f"mrr@{max(ks)}"] = _mean(
                    reciprocal_rank(needs(item), [by_id[i] for i in by_item[item["id"]]], max(ks)) for item in scored)
                row["ranked"] = {item_id: ids[:max(ks)] for item_id, ids in by_item.items()}
                if layout == "P" and scope == "company" and 10 in ks:
                    add_precision(row, scored, labels)
                rows.append(row)
    return {"scored_items": sum(bool(item["gold"]) for item in active),
            "abstain_items": [item["id"] for item in active if not item["gold"]],
            "rejected_items": rejected, "rows": rows,
            "judgment_version": judgments["version"] if judgments is not None else None}


def _mean(values):
    values = list(values)
    return round(sum(values) / len(values), 4) if values else None


def _holder(library, document_id, quote):
    squashed = re.sub(r"\s+", "", quote)
    return next((piece for piece in library if piece.document_id == document_id
                 and squashed in re.sub(r"\s+", "", piece.quote)), None)


def in_context(text, quote, margin=110):
    """The quote inside its passage, marked with « », found without regard to whitespace."""
    positions = [index for index, char in enumerate(text) if not char.isspace()]
    squashed = re.sub(r"\s+", "", quote)
    at = "".join(text[index] for index in positions).find(squashed)
    if at < 0:
        return f"«{quote}»"
    start, end = positions[at], positions[at + len(squashed) - 1] + 1
    return (("…" if start > margin else "") + text[max(0, start - margin):start] + f"«{text[start:end]}»"
            + text[end:end + margin] + ("…" if end + margin < len(text) else ""))


def sheet_rows(items, library):
    """One row per question for the human reviewer; only the last four columns are read back."""
    published = {item.document_id: item.published_at for item in library}
    for item in items:
        evidence, links = [], []
        for need in needs(item):
            evidence.append(" 또는 ".join(f"[{document_id} {published[document_id]}] {quote}" for document_id, quote in need))
            for document_id, quote in need:
                holder = _holder(library, document_id, quote)
                links.append((holder or next(piece for piece in library if piece.document_id == document_id)).source_url)
        yield {"번호": item["id"], "유형": item["type"], "기업": item["company"] or "(기업 미지정)", "기준일": item["as_of"],
               "질문": item["question"], "기대 답": item["answer"], "근거": "\n".join(evidence) or "(근거 없음: 판단 유보가 정답)",
               "원문 링크": "\n".join(dict.fromkeys(links)), "판정": "", "고친 질문": "", "고친 답": "", "메모": ""}


def write_sheet(items, library, path):
    """A .md path gives a quick plain-text sheet for any editor; anything else gives CSV for a spreadsheet."""
    if path.suffix != ".md":
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=SHEET_COLUMNS)
            writer.writeheader()
            writer.writerows(sheet_rows(items, library))
        return
    published = {item.document_id: item.published_at for item in library}
    blocks = ["# 검수 시트\n\n질문과 답을 읽고 « » 안의 근거가 그 답을 말하는지 확인한 뒤 `판정` 줄에 한 글자를 적습니다. "
              "ㅇ은 승인, ㅅ은 수정, ㄱ은 기각이에요. 수정할 때는 `판정` 아래에 `고친 질문: ...`이나 `고친 답: ...` 줄을 추가하세요. "
              "같은 문서를 쓰는 문항끼리 붙여 두었습니다."]
    for item in sorted(items, key=lambda item: (not item["gold"], item["gold"][0][0]["document_id"] if item["gold"] else "", item["id"])):
        lines = [f"## {item['id']} | {item['type']} | {item['company'] or '(기업 미지정)'} | 기준일 {item['as_of']}", "",
                 f"Q. {item['question']}", f"A. {item['answer']}"]
        if item.get("note"):
            lines.append(f"확인: {item['note']}")
        links = []
        for need in needs(item):
            document_id, quote = need[0]
            holder = _holder(library, document_id, quote)
            lines.append(f"근거 [{document_id}, {published[document_id]} 공개] {in_context(holder.quote, quote) if holder else f'«{quote}»'}")
            if len(need) > 1:
                lines.append("  같은 내용이 있는 문서: " + ", ".join(other for other, _ in need[1:]))
            links.append((holder or next(piece for piece in library if piece.document_id == document_id)).source_url)
        lines += [f"원문: {link}" for link in dict.fromkeys(links)] or ["근거 없음이 정답입니다. 기준일 이전에 공개된 문서가 없어야 해요."]
        lines += ["", "판정(ㅇ 승인 / ㅅ 수정 / ㄱ 기각): ", "메모: "]
        blocks.append("\n".join(lines))
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def read_sheet(path):
    if path.suffix != ".md":
        return {row["번호"]: row for row in csv.DictReader(path.open(encoding="utf-8-sig"))}
    rows, current = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = rows.setdefault(line[3:].split(" | ")[0].strip(), {})
        elif current is not None and line.split(":")[0].split("(")[0] in SHEET_COLUMNS[-4:]:
            current[line.split(":")[0].split("(")[0]] = line.partition(":")[2].strip()
    return rows


def accept(items, sheet, reviewer, today):
    """Apply the reviewer's decisions; rows without a decision keep their current state."""
    rows = read_sheet(sheet)
    reviewed = []
    for item in items:
        row = rows.get(item["id"], {})
        status = DECISIONS.get((row.get("판정") or "").strip().lower())
        if status:
            item = {**item, "review": {"status": status, "by": reviewer, "at": today, "note": (row.get("메모") or "").strip()}}
            if status == "edited":
                item["question"] = (row.get("고친 질문") or "").strip() or item["question"]
                item["answer"] = (row.get("고친 답") or "").strip() or item["answer"]
        reviewed.append(item)
    return reviewed


FORM_GROUPS = (("contract", ("공급계약",)), ("debt", ("채무보증", "금전대여", "차입", "담보제공")), ("major", ("주요사항보고서",)))


def form_group(title):
    return next((name for name, needles in FORM_GROUPS if any(needle in title for needle in needles)), "other")


def is_dev(corp_code):
    """Questions are split by company before any is written; a quarter of the companies are for tuning."""
    return int(sha256(corp_code.encode()).hexdigest(), 16) % 4 == 0


def sample_windows(library, rows, wanted, per_group, seed="b1", minimum=300):
    """Seeded pick of passages to write questions from: one per filing, two filings per company, equal form groups."""
    filings = {f"DART-{row['receipt_no']}": row for row in rows}
    order = sorted((item for item in library if WINDOW.match(item.evidence_id) and len(item.quote) >= minimum
                    and wanted(filings[item.document_id]["dart_corp_code"])),
                   key=lambda item: sha256(f"{seed}/{item.evidence_id}".encode()).hexdigest())
    picked, documents, companies, groups = [], set(), Counter(), Counter()
    for item in order:
        row = filings[item.document_id]
        group = form_group(row["title"])
        if item.document_id in documents or companies[row["dart_corp_code"]] == 2 or groups[group] == per_group:
            continue
        picked.append(item)
        documents.add(item.document_id)
        companies[row["dart_corp_code"]] += 1
        groups[group] += 1
    return picked


def draft_errors(draft, document):
    """Automatic gate before a person sees a drafted question."""
    errors = []
    texts = contiguous_texts(corpus(document)[0])
    quote = "".join(draft["quote"].split())
    if not quote or sum(text.count(quote) for parts in texts.values() for text in parts) != 1:
        errors.append("quote must appear exactly once in the filing")
    asked, passage = words(draft["question"]), " ".join(words(" ".join(piece.quote for piece in document)))
    if any(" ".join(asked[i:i + 4]) in passage for i in range(len(asked) - 3)):
        errors.append("question copies a four-token run from the passage")
    return errors


def table(report, ks):
    head = ["arm", "layout", "scope", "n"] + [f"recall@{k}" for k in ks] + [f"mrr@{max(ks)}"]
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    lines += ["| " + " | ".join(str(row[column]) for column in head) + " |" for row in report["rows"]]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "sheet", "accept", "run", "draft-sample", "draft-check"])
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--items", type=Path, default=ROOT / "db/seed/bench/set-a.json")
    inputs.add_argument("--suite", type=Path, help="local DATA-05 folder with pinned questions and expectations")
    parser.add_argument("--corpus", type=Path, help="pieces file from bench_corpus.py; default is the active snapshot")
    parser.add_argument("--reviewer", default="owner")
    parser.add_argument("--format", choices=["md", "csv"], default="md", help="review sheet: plain text or spreadsheet")
    parser.add_argument("--dense", action="store_true", help="add the dense and hybrid arms (minutes to hours on CPU)")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--per-group", type=int, default=15)
    parser.add_argument("--drafts", type=Path, help="drafted questions for draft-check")
    parser.add_argument("--judgments", type=Path, help="local versioned relevance judgments for run --suite")
    args = parser.parse_args()
    if args.suite and args.command not in {"check", "run"}:
        parser.error("--suite supports check and run only")
    if args.judgments and not (args.suite and args.command == "run"):
        parser.error("--judgments requires run --suite")
    scratch = ROOT / ".scratch/bench"
    sheet = scratch / f"{args.items.stem}-review.{args.format}"

    if args.corpus:
        import bench_corpus

        library, snapshot = bench_corpus.load(args.corpus), "pieces:" + sha256(args.corpus.read_bytes()).hexdigest()
    else:
        from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts

        ports = LocalAnalysisPorts()
        library, snapshot = ports.evidence(), ports.etl()["run_id"]

    if args.command == "draft-sample":
        import bench_corpus

        picked = sample_windows(library, bench_corpus.index_rows(), lambda code: is_dev(code) == (args.split == "dev"), args.per_group)
        target = scratch / f"set-b-{args.split}-passages.json"
        target.write_text(json.dumps([{"passage_id": item.evidence_id, "document_id": item.document_id,
                                       "company": item.entities["issuer"], "title": item.title,
                                       "published_at": item.published_at, "text": item.quote} for item in picked],
                                     ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(picked)} passages", Counter(form_group(item.title) for item in picked), target)
        return
    if args.command == "draft-check":
        by_document = {}
        for piece in library:
            if TITLE not in piece.evidence_id:
                by_document.setdefault(piece.document_id, []).append(piece)
        items, dropped = [], Counter()
        for number, draft in enumerate(json.loads(args.drafts.read_text(encoding="utf-8")), 1):
            errors = draft_errors(draft, by_document[draft["document_id"]])
            dropped.update(errors)
            if not errors:
                items.append({"id": f"B{args.split[0].upper()}{number:03d}", "type": draft["type"], "company": draft.get("company"),
                              "as_of": draft["as_of"], "question": draft["question"], "answer": draft["answer"],
                              "gold": [[{"document_id": draft["document_id"], "quote": draft["quote"]}]],
                              "note": draft.get("note", ""), "review": {"status": "draft"}})
        args.items.write_text(json.dumps({"set": f"B-{args.split}", "version": 1, "snapshot": snapshot, "items": items},
                                         ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(items)} kept, dropped: {dict(dropped)}")
        return

    if args.suite:
        data = load_suite(args.suite, snapshot)
    else:
        data = json.loads(args.items.read_text(encoding="utf-8"))
    errors = validate(data["items"], library)
    if errors:
        raise SystemExit("\n".join(errors))
    if args.command == "check":
        print(f"{len(data['items'])} items valid against {snapshot[:19]}")
    elif args.command == "sheet":
        scratch.mkdir(parents=True, exist_ok=True)
        write_sheet(data["items"], library, sheet)
        print(sheet)
    elif args.command == "accept":
        data["items"] = accept(data["items"], sheet, args.reviewer, datetime.now(timezone.utc).date().isoformat())
        args.items.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(Counter(item["review"]["status"] for item in data["items"]))
    else:
        ks = (4, 10)
        cache = (args.suite or scratch) / "embeddings.npz"
        reviews = args.judgments.read_bytes() if args.judgments else None
        report = evaluate(data["items"], library, ks, embedder(cache) if args.dense else None,
                          json.loads(reviews) if reviews is not None else None)
        if reviews is not None:
            report["judgments_sha256"] = sha256(reviews).hexdigest()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        report.update({"run": stamp, "snapshot": snapshot,
                       "review_status": dict(Counter(item["review"]["status"] for item in data["items"])),
                       "embedding": f"Qwen/Qwen3-Embedding-0.6B@{EMBEDDING_REVISION}" if args.dense else None})
        if args.suite:
            report.update(questions_sha256=data["questions_sha256"], expectations_sha256=data["expectations_sha256"])
            log = args.suite / "runs" / f"{stamp}-suite.json"
        else:
            report.update(items_file=str(args.items.resolve().relative_to(ROOT)), items_sha256=sha256(args.items.read_bytes()).hexdigest())
            log = ROOT / "docs/benchmark/runs" / f"{stamp}-{args.items.stem}.json"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("x", encoding="utf-8") as out:
            out.write(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
        print(table(report, ks), f"\n\nscored {report['scored_items']}, abstain {len(report['abstain_items'])}, log {log}")


if __name__ == "__main__":
    main()
