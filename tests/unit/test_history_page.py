"""The public lookup page is written for a first-time reader: no house jargon, and its numbers are the recorded ones."""

from datetime import date, timedelta
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "deploy/history"
WRITTEN = [PAGE / name for name in ("index.html", "app.js", "history.mjs", "comparison.svg")]
MAIN_RUN = ROOT / "docs/benchmark/runs/20261211T100906Z-case-compare.json"
# Words only the makers use, the two punctuation marks the house style leaves out, and a second word for 기업.
NOT_FOR_READERS = re.compile(r"크기 값|제목 규칙|대응 묶음|보정 후 유의|—|·|ㆍ| 및 |(?<![자열])(?<!주식)회사")


def test_the_page_and_its_figure_use_no_house_jargon():
    for path in WRITTEN:
        found = NOT_FOR_READERS.findall(path.read_text(encoding="utf-8"))
        assert not found, f"{path.name}: {sorted(set(found))}"


def test_the_numbers_written_on_the_page_are_the_recorded_ones():
    run = json.loads(MAIN_RUN.read_text(encoding="utf-8"))
    page = (PAGE / "index.html").read_text(encoding="utf-8")

    def share(part: str, kind: str, group: str) -> str:
        row = run[part]["behaviours"][kind]
        with_it, of = (row["watch_with"], row["watch"]) if group == "watch" else (row["control_with"], row["controls"])
        return f"{100 * with_it / of:.1f}%"

    own = json.loads((ROOT / "docs/benchmark/runs/20261211T164925Z-case-compare.json").read_text(encoding="utf-8"))
    narrowed_bond = own["first_event_is_its_own"]["behaviours"]["convertible_bond_issue"]
    bond = run["all"]["behaviours"]["convertible_bond_issue"]
    expected = [f"{bond['watch']}곳 가운데 {bond['watch_with']}곳({share('all', 'convertible_bond_issue', 'watch')})",
                f"{bond['controls']}곳 가운데 {bond['control_with']}곳({share('all', 'convertible_bond_issue', 'control')})",
                f"{run['all']['sets']}곳 가운데 {run['all']['sets'] - run['no_event_since_2019']['sets']}곳에서 비교에 쓴 첫 문제나 조치보다 이른 문제나 조치",
                f"대상 기업의 {share('all', 'debt_guarantee', 'watch')}, 비교군의 {share('all', 'debt_guarantee', 'control')}",
                f"대상 기업의 {share('no_event_since_2019', 'convertible_bond_issue', 'watch')}, 비교군의 {share('no_event_since_2019', 'convertible_bond_issue', 'control')}",
                f"{run['all']['sets']}곳 가운데 {run['all']['sets'] - own['first_event_is_its_own']['sets']}곳은 첫 문제나 조치가",
                "대상 기업의 {:.1f}%, 비교군의 {:.1f}%".format(*(100 * narrowed_bond[part] / narrowed_bond[of] for part, of in (("watch_with", "watch"), ("control_with", "controls"))))]
    for words in expected:
        assert words in page, words


# Gate 1 of the copy review (ADR 4003.08): what a machine can check about every sentence a visitor reads.
OFFICIAL_NAMES = ("타인에 대한 채무보증", "타인에 대한 담보 제공")  # form names, kept as the exchange writes them
TRANSLATIONESE = re.compile(r"것입니다|것이다|에 대한|에 관한|에 있어서|[을를] 통해|로부터|에 의해|에 의한|에 의하면|되어지|지게 됩|고 있는 중|가지고 있")
SPOKEN_ENDING = re.compile(r"(어요|아요|해요|예요|이에요|나요|가요|까요|세요|네요|죠)[.?!]?$")
REPLACED_NAMES = re.compile(r"행동 공시|타인 지원|주의 사건|주의 기업")
LONGEST = 80


def visible_sentences() -> list[tuple[str, str]]:
    """Every sentence a visitor reads, with where it is written: the page, the page's script, the term list and the figure."""
    import html as markup
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from riskgraph.domain.disclosure_history import KINDS

    page = (PAGE / "index.html").read_text(encoding="utf-8")
    head = re.findall(r"<title>(.*?)</title>|<meta name=\"description\" content=\"(.*?)\"", page)
    body = re.sub(r"<head>.*?</head>|<img[^>]*>", "", page, flags=re.S)  # the picture's alternative text is a list of its numbers
    body = re.sub(r"</(p|h1|h2|li|dt|dd|summary|label|button|strong)>", "\n", body)
    blocks = [("index.html", markup.unescape(re.sub(r"<[^>]+>", " ", block))) for block in body.split("\n")]
    blocks += [("index.html", text) for pair in head for text in pair if text]
    script = (PAGE / "app.js").read_text(encoding="utf-8")
    blocks += [("app.js", re.sub(r"\$\{[^}]*\}", "N", text)) for text in re.findall(r"[`\"]([^`\"\n]*[가-힣][^`\"\n]*)[`\"]", script)]
    histories = json.loads((PAGE / "data.json").read_text(encoding="utf-8"))
    blocks += [("data.json", size) for size in {re.sub(r"[\d.,]*\d", "0", event[4]) for company in histories["companies"] for event in company["events"]}]
    blocks += [("KINDS", plain) for _, _, plain in KINDS.values()] + [("KINDS", label) for label, _, _ in KINDS.values()]
    figure = re.sub(r"<desc.*?</desc>", "", (PAGE / "comparison.svg").read_text(encoding="utf-8"), flags=re.S)
    blocks += [("comparison.svg", markup.unescape(text)) for text in re.findall(r">([^<>]*[가-힣][^<>]*)<", figure)]
    found = []
    for where, block in blocks:
        for sentence in re.split(r"(?<=[.?!])\s+", " ".join(block.split())):
            if re.search(r"[가-힣]", sentence):
                found.append((where, sentence.strip()))
    return found


def test_every_visible_sentence_passes_the_machine_gate():
    broken = []
    for where, sentence in visible_sentences():
        checked = sentence
        for name in OFFICIAL_NAMES:
            checked = checked.replace(name, "")
        for rule, hit in (("번역투 표지", TRANSLATIONESE.search(checked)), ("해요체", SPOKEN_ENDING.search(checked)),
                          ("바꾼 이름", REPLACED_NAMES.search(checked)), ("쌍점으로 든 예", "예:" in checked),
                          (f"{LONGEST}자 초과", len(sentence) > LONGEST)):
            if hit:
                broken.append(f"[{rule}] {where}: {sentence}")
    assert not broken, "\n" + "\n".join(broken)


def test_the_latest_filings_of_the_data_file_have_been_read():
    # a filing without a size here has none on the site either, so a longer list is committed only after filing_sizes.py has read its new bodies
    from riskgraph.domain.filing_size import RULES

    histories = json.loads((PAGE / "data.json").read_text(encoding="utf-8"))
    since = str(date.fromisoformat(histories["period"][1]) - timedelta(days=90))
    sizes = [event[4] for company in histories["companies"] for event in company["events"] if event[1] in RULES and event[0] >= since]
    assert sum(map(bool, sizes)) > 0.8 * len(sizes)
