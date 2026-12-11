"""The public lookup page is written for a first-time reader: no house jargon, and its numbers are the recorded ones."""

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "deploy/history"
WRITTEN = [PAGE / name for name in ("index.html", "app.js", "history.mjs", "comparison.svg")]
MAIN_RUN = ROOT / "docs/benchmark/runs/20261211T100906Z-case-compare.json"
# Words only the makers use, the two punctuation marks the house style leaves out, and a second word for 기업.
NOT_FOR_READERS = re.compile(r"크기 값|제목 규칙|대응 묶음|보정 후 유의|—|·|ㆍ|(?<![자열])회사")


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

    bond = run["all"]["behaviours"]["convertible_bond_issue"]
    expected = [f"{bond['watch']}곳 중 {bond['watch_with']}곳({share('all', 'convertible_bond_issue', 'watch')})",
                f"{bond['controls']}곳 중 {bond['control_with']}곳({share('all', 'convertible_bond_issue', 'control')})",
                f"주의 기업 {share('all', 'debt_guarantee', 'watch')}, 비교군 {share('all', 'debt_guarantee', 'control')}",
                f"{share('no_event_since_2019', 'convertible_bond_issue', 'watch')} 대 {share('no_event_since_2019', 'convertible_bond_issue', 'control')}"]
    for words in expected:
        assert words in page, words
