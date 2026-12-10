from pathlib import Path
import pytest


def test_post_cutoff_filing_fails_before_reading_or_writing_a_capture(tmp_path):
    from filing_catalog import serving_rows

    catalog = tmp_path / "document-inputs.jsonl"
    catalog.write_text('{"time_partition":"after_cutoff","published_at":"2023-07-01","cutoff":"2023-06-30"}\n')
    with pytest.raises(ValueError, match="cutoff"):
        serving_rows(catalog)
    catalog.write_text('{"time_partition":"as_of","published_at":"2023-07-01","cutoff":"2023-06-30"}\n')
    with pytest.raises(ValueError, match="cutoff"):
        serving_rows(catalog)


def test_index_title_supplies_its_own_company_name_and_date():
    from filing_catalog import index_heading

    assert index_heading("색인기업/보고서 이름/2019.03.19", "2019-03-19") == ("색인기업", "보고서 이름")
    with pytest.raises(ValueError, match="date"):
        index_heading("색인기업/보고서 이름/2019.03.20", "2019-03-19")


def test_historical_company_uses_corp_code_even_when_viewer_has_a_new_name():
    from filing_catalog import filing_identity

    row = {"filing_company": "당시회사", "dart_corp_code": "00141404", "index_company_label": "현재회사"}
    ledger = {**row, "official_list_url": "https://dart.fss.or.kr/dsab007/detailSearch.ax?textCrpNm=당시회사"}
    assert filing_identity(row, ledger, "현재회사", "openCorpInfoNew('00141404',") == ("당시회사", "00141404")
    with pytest.raises(ValueError):
        filing_identity(row, ledger, "현재회사", "openCorpInfoNew('12345678',")
