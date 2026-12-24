import io
import json
import zipfile

import filing_sizes

LENDING = """<html><body><table>
<tr><td rowspan="4">2. 금전대여 내역</td><td>거래일자</td><td>2022-11-15</td></tr>
<tr><td>대여금액(원)</td><td>30,000,000,000</td></tr>
<tr><td>자기자본(원)</td><td>362,319,000,000</td></tr>
<tr><td>자기자본대비(%)</td><td>8.28</td></tr>
<tr><td colspan="2">4. 금전대여 총 잔액(원)</td><td>30,000,000,000</td></tr>
</table></body></html>"""


def zipped(markup: str) -> bytes:
    """A filing body as OpenDART hands it out."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as bundle:
        bundle.writestr("body.xml", markup)
    return packed.getvalue()


def test_the_size_is_read_from_the_tables_of_a_filing_body():
    assert filing_sizes.size_in("lending", "금전대여결정", zipped(LENDING)) == "300억 원(자기자본의 8.28%)"
    assert filing_sizes.size_in("debt_guarantee", "타인에대한채무보증결정", zipped(LENDING)) == ""


def test_filling_replaces_the_sizes_of_the_saved_bodies_and_leaves_the_rest(tmp_path, monkeypatch, capsys):
    histories, saved = tmp_path / "data.json", tmp_path / "raw"
    saved.mkdir()
    (saved / "20221115800265.zip").write_bytes(zipped(LENDING))
    (saved / "20221118800001.zip").write_bytes(zipped("<html>no table</html>"))
    events = [["2022-11-15", "lending", "금전대여결정", "20221115800265", "자기자본대비 8.28%", 0],
              ["2022-11-16", "lending", "금전대여결정", "20221116800001", "", 0], ["2022-11-17", "managed_issue", "관리종목지정", "20221117800001", "", 0],
              ["2022-11-18", "lending", "금전대여결정", "20221118800001", "다른 규칙이 읽은 값", 0], ["2022-11-19", "lending", "금전대여결정", "20221119800001", "그대로", 0]]
    histories.write_text(json.dumps({"companies": [{"stock_code": "000010", "events": events}]}), encoding="utf-8")
    monkeypatch.setattr(filing_sizes, "SAVED", (saved,))
    filing_sizes.fill(histories)
    found = json.loads(histories.read_text(encoding="utf-8"))["companies"][0]["events"]
    assert [event[4] for event in found] == ["300억 원(자기자본의 8.28%)", "", "", "", "그대로"]
    assert [event[:4] + event[5:] for event in found] == [event[:4] + event[5:] for event in events]
    assert json.loads(capsys.readouterr().out) == {"lending": {"filings": 4, "read": 2, "with_size": 2}}
