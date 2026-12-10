import pytest

from dev03_dart_selection import link_selection


SELECTED = {"rcept_no": "20230818000424", "rcept_dt": "20230818", "corp_code": "00141404"}
ACQUIRED = {
    "document_id": "DART-20230818000424", "published_at": "2023-08-18",
    "dart_corp_code": "00141404", "cutoff": "2023-08-31", "time_partition": "as_of",
}


def test_authenticated_selection_links_three_values_without_urls():
    result = link_selection(SELECTED, [ACQUIRED])
    assert result["document_id"] == ACQUIRED["document_id"]
    assert result["receipt_date"] == "2023-08-18"
    assert result["corp_code"] == "00141404"
    assert result["status"] == "matched"
    assert all("url" not in field for field in result)


@pytest.mark.parametrize("change", [
    {"rcept_dt": "20230819"}, {"rcept_no": "20230818000999"},
    {"corp_code": "00141405"}, {"request_url": "not permitted"},
])
def test_mismatched_or_unsanitized_selection_is_rejected(change):
    with pytest.raises(ValueError):
        link_selection(SELECTED | change, [ACQUIRED])


def test_post_cutoff_catalog_row_is_rejected():
    after = ACQUIRED | {"time_partition": "after_cutoff", "cutoff": "2023-08-17"}
    with pytest.raises(ValueError):
        link_selection(SELECTED, [after])
