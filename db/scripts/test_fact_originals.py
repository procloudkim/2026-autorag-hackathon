import json
from datetime import date

import fact_originals
import opendart_list
import pytest


def test_the_plain_filing_of_the_same_form_is_the_original():
    listed = [{"report_nm": "[기재정정]타인에대한채무보증결정", "rcept_no": "2"}, {"report_nm": "타인에대한채무보증결정", "rcept_no": "1"},
              {"report_nm": "단일판매ㆍ공급계약체결", "rcept_no": "3"}]
    assert fact_originals.original(listed, "타인에대한채무보증결정")["rcept_no"] == "1"
    assert fact_originals.original(listed[:1], "타인에대한채무보증결정")["rcept_no"] == "2"
    assert fact_originals.original(listed, "유상증자결정") is None


def test_do_not_seed_an_arbitrary_receipt_or_a_correction_in_place_of_a_first_submission():
    form = "주요사항보고서(전환사채권발행결정)"
    filings = [{"report_nm": form, "rcept_no": n} for n in ("1", "2")]
    correction = {"report_nm": "[기재정정]" + form, "rcept_no": "3"}
    assert fact_originals.original(filings, form) is None
    assert fact_originals.original([correction], form) is None
    assert fact_originals.original([correction, filings[0]], form) == filings[0]


def test_an_attachment_is_not_the_exchange_filing_to_backfill():
    form = "타인에대한채무보증결정"
    attachment = {"report_nm": "[첨부추가]" + form, "rcept_no": "20211026900434"}
    assert fact_originals.original([attachment], form) is None


@pytest.mark.parametrize("change", [{}, {"corp_code": "00999999"}, {"rcept_dt": "20171025"}])
def test_a_new_older_body_keeps_the_issuer_code_used_to_find_it(tmp_path, monkeypatch, change):
    seed = tmp_path / "originals.json"
    monkeypatch.setattr(fact_originals, "SEED", seed)
    monkeypatch.setattr(opendart_list, "read_key", lambda home: "")
    source = {"receipt_no": "2", "company": "가나", "dart_corp_code": "00123456"}
    monkeypatch.setattr(fact_originals.bench_corpus, "index_rows", lambda: [source])
    request = {"document_id": "DART-2", "corrects_day": date(2017, 10, 24), "base_form": "금전대여결정"}
    monkeypatch.setattr(fact_originals, "reader", lambda *args: lambda: [request])
    filing = {"report_nm": "금전대여결정", "rcept_no": "1", "rcept_dt": "20171024", "corp_code": "00123456"}
    monkeypatch.setattr(fact_originals, "listed_on", lambda *args: [{**filing, **change}])
    monkeypatch.setattr(fact_originals.bench_corpus, "fetch", lambda *args: {})
    if change:
        with pytest.raises(ValueError, match="DART"):
            fact_originals.main()
        assert not seed.exists()
        return
    fact_originals.main()
    original, = json.loads(seed.read_text())
    assert original.get("corp_code") == source["dart_corp_code"]


def test_backfill_uses_the_verified_receipt_and_its_publication_date(tmp_path, monkeypatch):
    monkeypatch.setattr(fact_originals, "SEED", tmp_path / "originals.json")
    monkeypatch.setattr(opendart_list, "read_key", lambda home: "")
    reference = fact_originals.bench_corpus.filing_versions()["20230823000431"]
    source = {**reference, "company": "가나"}
    monkeypatch.setattr(fact_originals.bench_corpus, "index_rows", lambda: [source])
    form = "주요사항보고서(전환사채권발행결정)"
    request = {"document_id": "DART-20230823000431", "corrects_day": date(2023, 6, 22), "base_form": form}
    monkeypatch.setattr(fact_originals, "reader", lambda *args: lambda: [request])

    def listed(key, code, day):
        assert day == "20230623"
        return [{"report_nm": form, "rcept_no": n, "rcept_dt": day, "corp_code": code} for n in ["20230622000508", "20230622000511"]]

    monkeypatch.setattr(fact_originals, "listed_on", listed)
    monkeypatch.setattr(fact_originals.bench_corpus, "fetch", lambda *args: {})
    fact_originals.main()
    original, = json.loads(fact_originals.SEED.read_text())
    assert original["receipt_no"] == "20230622000511"
