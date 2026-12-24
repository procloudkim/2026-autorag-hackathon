import json

import history_refresh


def test_the_days_to_fetch_are_cut_into_weeks_that_end_on_the_last_day():
    assert history_refresh.weeks("2023-12-30", "2024-01-14") == [("2023-12-30", "2024-01-05"), ("2024-01-06", "2024-01-12"), ("2024-01-13", "2024-01-14")]
    assert history_refresh.weeks("2024-01-15", "2024-01-14") == []  # already up to date


def test_a_refresh_that_would_lose_companies_or_filings_is_refused():
    import pytest

    def company(code, numbers):
        return {"stock_code": code, "events": [["2023-12-29", "test", "title", str(n), "", 0] for n in numbers]}

    base = {"period": ["2019-01-02", "2023-12-29"], "companies": [company("A", [1, 2]), company("B", [])]}
    period = ["2019-01-02", "2024-01-05"]
    history_refresh.checked(base, {"period": period, "companies": [company("A", [1, 2, 3]), company("B", [])]})
    with pytest.raises(SystemExit):
        history_refresh.checked(base, {"period": period, "companies": [company("A", [1]), company("B", [])]})
    with pytest.raises(SystemExit):
        history_refresh.checked(base, {"period": period, "companies": [company("A", [1, 2])]})


def test_same_count_cannot_hide_replaced_receipts_or_company_changes():
    import pytest

    def history(code, events):
        return {"period": ["2019-01-02", "2023-12-29"], "companies": [{"stock_code": code, "events": events}]}

    event = ["2023-08-18", "test", "title", "20230818000424", "", 0]
    base = history("006740", [event])
    assert history_refresh.checked(base, base) == base
    for output in [
        history("006740", [[*event[:3], "20230818000425", "", 0]]),
        history("other", [event]),
        history("006740", [["2023-08-17", *event[1:]]]),
        history("006740", [event, event]),
    ]:
        with pytest.raises(SystemExit):
            history_refresh.checked(base, output)


def sized(*sizes, days=("2026-12-20",) * 9):
    """The histories of one company with a lending filing for each size text."""
    events = [[day, "lending", "금전대여결정", f"2026122090000{n}", size, 0] for n, (day, size) in enumerate(zip(days, sizes))]
    return {"period": ["2019-01-02", "2026-12-21"], "companies": [{"name": "가나", "stock_code": "000010", "events": events}]}


def test_a_size_may_be_filled_or_worded_anew_but_never_lost():
    import pytest

    for before, after in (("", "50억 원"), ("자기자본대비 12.1%", "50억 원(자기자본의 12.1%)")):
        assert history_refresh.checked(sized(before), sized(after)) == sized(after)
    with pytest.raises(SystemExit):
        history_refresh.checked(sized("50억 원"), sized(""))


def test_a_follow_up_mark_may_come_with_the_body_but_never_goes():
    import pytest

    first, marked = sized("무죄"), history_refresh.with_sizes(sized(""), {"20261220900000": "무죄"})
    assert history_refresh.checked(first, marked) == marked and marked["companies"][0]["events"][0][5] == 1
    with pytest.raises(SystemExit):
        history_refresh.checked(marked, first)


def test_a_size_read_in_this_repository_goes_to_the_filing_with_its_receipt_number():
    found = history_refresh.with_sizes(sized("", "낡은 값", "그대로"), {"20261220900000": "50억 원", "20261220900001": "60억 원", "1": "70억 원"})
    assert [event[4] for event in found["companies"][0]["events"]] == ["50억 원", "60억 원", "그대로"]


def test_a_size_withdrawn_in_this_repository_leaves_the_site_and_one_the_daily_run_read_later_stays():
    found = history_refresh.with_sizes(sized("틀린 값", "낡은 값", "어제 읽은 값"), history_refresh.reviewed_sizes(sized("", "50억 원")))
    assert [event[4] for event in found["companies"][0]["events"]] == ["", "50억 원", "어제 읽은 값"]


def test_filings_whose_kind_states_a_size_and_that_have_none_are_asked_for_the_newest_first():
    histories = sized("", "", "50억 원", "", days=("2026-11-20", "2026-11-21", "2026-12-20", "2026-12-20"))
    histories["companies"][0]["events"].append(["2026-12-20", "managed_issue", "관리종목지정", "20261220900009", "", 0])
    assert history_refresh.unsized(histories, "2026-11-21") == [("lending", "금전대여결정", receipt) for receipt in ("20261220900003", "20261220900001")]


def test_a_run_reads_every_body_the_file_of_this_repository_does_not_settle_however_old_that_file_is(tmp_path, monkeypatch):
    import sys

    from test_filing_sizes import LENDING, zipped

    reviewed = sized("", "", days=("2026-11-20", "2026-12-20"))  # ends on 2026-12-21: the first filing is settled as stating nothing
    public = {**sized("", "틀린 값", "", days=("2026-11-20", "2026-12-20", "2027-01-05")), "period": ["2019-01-02", "2027-03-01"], "kinds": {}}
    asked, files = [], {name: tmp_path / f"{name}.json" for name in ("reviewed", "public", "output")}
    files["reviewed"].write_text(json.dumps(reviewed), encoding="utf-8")
    files["public"].write_text(json.dumps(public), encoding="utf-8")
    monkeypatch.setattr(history_refresh, "HISTORIES", files["reviewed"])
    monkeypatch.setattr(history_refresh.disclosure_index, "private_key", lambda: "unused")
    monkeypatch.setattr(history_refresh.bench_corpus, "official_get", lambda key: lambda receipt: asked.append(receipt) or zipped(LENDING))
    monkeypatch.setattr(sys, "argv", ["history_refresh.py", str(files["public"]), str(files["output"]), "--through", "2027-03-01"])
    history_refresh.main()
    assert asked == ["20261220900002", "20261220900001"]
    found = json.loads(files["output"].read_text(encoding="utf-8"))["companies"][0]["events"]
    assert [event[4] for event in found] == ["", "300억 원(자기자본의 8.28%)", "300억 원(자기자본의 8.28%)"]


def test_a_filing_that_cannot_be_read_never_holds_up_the_others():
    from test_filing_sizes import LENDING, zipped

    bodies = {"1": zipped(LENDING), "2": b"<result><status>014</status></result>", "4": zipped("<html>no table</html>")}
    def get(receipt):
        if receipt == "3":
            raise TimeoutError("OpenDART did not answer")
        return bodies[receipt]

    filings = [("lending", "금전대여결정", receipt) for receipt in ("2", "3", "4", "1")]
    assert history_refresh.read_sizes(filings, get, pause=0) == ({"1": "300억 원(자기자본의 8.28%)"}, {"BadZipFile": 1, "TimeoutError": 1})
    assert history_refresh.read_sizes(filings, get, seconds=0) == ({}, {"not_asked": 4})  # nor does a slow service


def test_every_run_merges_the_collected_former_names_even_when_there_is_no_day_to_fetch(tmp_path, monkeypatch):
    import sys

    def company(name, code, **more):
        return {"name": name, "stock_code": code, "market": "Y", **more, "events": []}

    collected = tmp_path / "company-old-names.json"
    collected.write_text(json.dumps({"006740": [["영풍제지", "2024-03-29", "20240329800001"]],
                                     "030210": [["KTB투자증권", "2022-03-30", "20220330800001"], ["케이티비투자증권", "2022-03-30", "20220324000001"]],
                                     "086450": [["동국제약", "2026-11-27", "20261127900001"]],          # the file still has this name
                                     "000010": [["가나", "2026-12-15", "20261215900001"]]}), encoding="utf-8")  # after the days the file covers
    monkeypatch.setattr(history_refresh, "OLD_NAMES", collected)
    monkeypatch.setattr(history_refresh.disclosure_index, "private_key", lambda: "unused")
    base, output = tmp_path / "base.json", tmp_path / "output.json"
    base.write_text(json.dumps({"period": ["2019-01-02", "2026-12-11"], "kinds": {}, "companies": [
        company("블루산업개발", "006740"), company("다올투자증권", "030210"), company("동국제약", "086450"), company("다라", "000010"),
        company("마바", "000020", old=[["사아", "2026-12-10"]])]}), encoding="utf-8")
    for source in (base, output):  # the second run starts from what the first one wrote
        monkeypatch.setattr(sys, "argv", ["history_refresh.py", str(source), str(output), "--through", "2026-12-11"])
        history_refresh.main()
        found = json.loads(output.read_text(encoding="utf-8"))
        assert found["period"] == ["2019-01-02", "2026-12-11"]
        assert {item["stock_code"]: item.get("old") for item in found["companies"]} == {
            "006740": [["영풍제지", "2024-03-29"]], "030210": [["KTB투자증권", "2022-03-30"], ["케이티비투자증권", "2022-03-30"]],
            "086450": None, "000010": None, "000020": [["사아", "2026-12-10"]]}


def test_the_file_in_the_repository_carries_the_collected_former_names_and_the_words_for_each_kind():
    histories = json.loads((history_refresh.ROOT / "deploy/history/data.json").read_text(encoding="utf-8"))
    assert history_refresh.with_collected_names(histories) == histories  # else run history_refresh.py on it, with --through its last day
    assert {company["stock_code"]: company.get("old") for company in histories["companies"]}["006740"] == [["영풍제지", "2025-10-02"]]
    assert histories["kinds"] == history_refresh.TERMS  # or Pages refuses the daily file


def test_the_daily_run_installs_the_locked_versions_of_what_reads_the_tables():
    import tomllib

    lines = (history_refresh.ROOT / "db/scripts/history-refresh-requirements.txt").read_text(encoding="utf-8").splitlines()
    locked = {package["name"]: package for package in tomllib.loads((history_refresh.ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]}
    wanted = {"beautifulsoup4", *(needed["name"] for needed in locked["beautifulsoup4"]["dependencies"])}
    assert [line for line in lines if not line.startswith("#")] == [
        f"{name}=={locked[name]['version']} --hash={locked[name]['wheels'][0]['hash']}" for name in sorted(wanted)]
    workflow = (history_refresh.ROOT / ".github/workflows/history-refresh.yml").read_text(encoding="utf-8")
    assert workflow.index("history-refresh-requirements.txt") < workflow.index("db/scripts/history_refresh.py")
