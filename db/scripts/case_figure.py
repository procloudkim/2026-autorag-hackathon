"""Draw the comparison of 주의 기업 and 비교군 as one picture, from the recorded runs.

    .venv/bin/python -B db/scripts/case_figure.py     # writes docs/benchmark/comparison.svg
"""

import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "docs/benchmark/runs"
MAIN_RUN = RUNS / "20261211T100906Z-case-compare.json"                # the run fixed before results (ADR 4002.16)
ALLOTMENT_RUN = RUNS / "20261211T112553Z-case-compare-allotment.json"  # reference only (ADR 4002.19)
TARGET = ROOT / "docs/benchmark/comparison.svg"

PRIMARY = (("convertible_bond_issue", "전환사채 발행 결정"), ("controlling_shareholder_change", "최대주주 변경"),
           ("controlling_stake_pledged", "최대주주 변경을 수반하는 주식 담보 제공"), ("lending", "금전대여 결정"))
REFERENCE = (("third_party_allotment", "제3자배정 유상증자 결정"), ("other_rights_issue", "그 밖의 유상증자 결정"))

# The workspace's ink, muted text, line and surface; the one series hue passed the palette check, the comparison group is gray.
INK, MUTED, LINE, SURFACE, WATCH, CONTROL, LINK = "#0f1b2d", "#5b6a80", "#d9dee7", "#ffffff", "#257de0", "#7a8494", "#c5d3e6"
FONT = "Pretendard, 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', system-ui, sans-serif"
WIDTH, ZERO, PER_POINT, AXIS_END, RADIUS, ROW = 760, 96, 18, 30, 6, 52


def share(row: dict, group: str) -> float:
    with_it, of = (row["watch_with"], row["watch"]) if group == "watch" else (row["control_with"], row["controls"])
    return round(100 * with_it / of, 1)


def rows(main: dict, allotment: dict) -> list[dict]:
    """One row per behaviour: the share of each group as (low, high), equal unless the pairing rule moves it."""
    found = [{"label": label, "primary": True, "note": "통계적으로 유의함 (다중 비교 보정 후)" if main["all"]["behaviours"][kind]["kept"] else "통계적으로 유의하지 않음",
              **{group: (share(main["all"]["behaviours"][kind], group),) * 2 for group in ("watch", "control")}}
             for kind, label in PRIMARY]
    for kind, label in REFERENCE:
        both = [allotment[pairing]["behaviours"][kind] for pairing in ("all", "one_candidate_is_enough")]
        found.append({"label": label, "primary": False, "note": "세는 방식에 따라 달라지는 범위",
                      **{group: (min(share(row, group) for row in both), max(share(row, group) for row in both))
                         for group in ("watch", "control")}})
    return found


def figure(rows: list[dict], sets: int, controls: int) -> str:
    def x(percent: float) -> float:
        return ZERO + percent * PER_POINT

    def printed(span: tuple[float, float]) -> str:
        return f"{span[0]}%" if span[0] == span[1] else f"{span[0]}~{span[1]}%"

    def mark(span: tuple[float, float], y: float, colour: str) -> str:  # a dot, stretched into a capsule over a range
        return (f'<rect x="{x(span[0]) - RADIUS:.1f}" y="{y - RADIUS}" width="{x(span[1]) - x(span[0]) + 2 * RADIUS:.1f}" height="{2 * RADIUS}" '
                f'rx="{RADIUS}" fill="{colour}" stroke="{SURFACE}" stroke-width="2"/>')

    def text(at: float, y: float, words: str, size: int = 13, colour: str = INK, anchor: str = "start", weight: int = 400, halo: bool = False) -> str:
        over_the_scale = f' paint-order="stroke" stroke="{SURFACE}" stroke-width="4"' if halo else ""  # a value printed across a scale line
        return (f'<text x="{at:.1f}" y="{y}" font-size="{size}" fill="{colour}" text-anchor="{anchor}" font-weight="{weight}"{over_the_scale}>'
                f'{escape(words)}</text>')

    parts, y = [], 142
    sections = (("결과를 보기 전에 정한 비교 항목 4개", [row for row in rows if row["primary"]]),
                ("결과를 본 뒤에 참고로 추가한 분석", [row for row in rows if not row["primary"]]))
    for heading, members in sections:
        parts.append(text(24, y, heading, 12, MUTED, weight=600))
        for row in members:
            y += ROW
            track = y - 6
            parts += [f'<line x1="{x(tick)}" y1="{track - 12}" x2="{x(tick)}" y2="{track + 12}" stroke="{LINE}" stroke-width="1"/>'
                      for tick in range(0, AXIS_END + 1, 10)]  # short of the row's name, which the scale would cut through
            parts.append(f'<text x="24" y="{y - 26}" font-size="13" fill="{INK}" font-weight="600">{escape(row["label"])}'
                         f'<tspan dx="10" font-size="12" font-weight="400" fill="{MUTED}">{escape(row["note"])}</tspan></text>')
            if row["watch"][0] > row["control"][1]:
                parts.append(f'<line x1="{x(row["control"][1]):.1f}" y1="{track}" x2="{x(row["watch"][0]):.1f}" y2="{track}" stroke="{LINK}" stroke-width="2"/>')
            parts += [mark(row["control"], track, CONTROL), mark(row["watch"], track, WATCH),
                      text(x(row["control"][0]) - RADIUS - 6, track + 4, printed(row["control"]), colour=MUTED, anchor="end", halo=True),
                      text(x(row["watch"][1]) + RADIUS + 6, track + 4, printed(row["watch"]), weight=600, halo=True)]
        y += 36
    parts += [text(x(tick), y - 14, f"{tick}%", 12, MUTED, "middle") for tick in range(0, AXIS_END + 1, 10)]
    notes = (f"대상 기업 {sets}곳마다 시장이 같고 자산 규모가 비슷한 기업을 {controls // sets}곳씩 짝지어 모두 {controls}곳과 비교했습니다.",
             "이 그림에서는 순서만 알 수 있습니다. 공시가 문제나 조치의 원인인지는 알 수 없습니다.",
             "유상증자의 막대는 두 가지 방식으로 센 비율 가운데 작은 값과 큰 값을 잇습니다.")
    parts += [text(24, y + 12 + 18 * line, note, 12, MUTED) for line, note in enumerate(notes)]
    height = y + 12 + 18 * len(notes)
    summary = "; ".join(f'{row["label"]} 대상 기업 {printed(row["watch"])} 대 비교군 {printed(row["control"])}' for row in rows)
    head = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" role="img" '
            f'aria-labelledby="title desc" font-family="{FONT}" style="font-variant-numeric: tabular-nums">',
            '<title id="title">첫 문제나 조치 전 1년 동안 각 공시를 낸 기업의 비율</title>', f'<desc id="desc">{escape(summary)}</desc>',
            f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="8" fill="{SURFACE}" stroke="{LINE}"/>',
            text(24, 40, "첫 문제나 조치 전 1년 동안 각 공시를 낸 기업의 비율", 16, weight=600),
            text(24, 62, "대상 기업은 첫 문제나 조치 전 1년, 비교군은 같은 1년 동안 각 공시를 한 번이라도 낸 곳을 셌습니다.", 13, MUTED),
            mark((0, 0), 84, WATCH).replace(f'x="{x(0) - RADIUS:.1f}"', 'x="24"'), text(42, 88, "대상 기업 (기업이 알린 문제나 거래소가 내린 조치가 있었던 기업)", 12),
            mark((0, 0), 102, CONTROL).replace(f'x="{x(0) - RADIUS:.1f}"', 'x="24"'), text(42, 106, "비교군 (그때까지 문제나 조치가 없었던 비슷한 기업)", 12)]
    return "\n".join([*head, *parts, "</svg>"]) + "\n"


def main():
    main_run, allotment = (json.loads(path.read_text(encoding="utf-8")) for path in (MAIN_RUN, ALLOTMENT_RUN))
    one = main_run["all"]["behaviours"][PRIMARY[0][0]]
    TARGET.write_text(figure(rows(main_run, allotment), sets=one["watch"], controls=one["controls"]), encoding="utf-8")
    print(TARGET.relative_to(ROOT))


if __name__ == "__main__":
    main()
