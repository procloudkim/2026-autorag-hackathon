import fact_originals


def test_the_plain_filing_of_the_same_form_is_the_original():
    listed = [{"report_nm": "[기재정정]타인에대한채무보증결정", "rcept_no": "2"}, {"report_nm": "타인에대한채무보증결정", "rcept_no": "1"},
              {"report_nm": "단일판매ㆍ공급계약체결", "rcept_no": "3"}]
    assert fact_originals.original(listed, "타인에대한채무보증결정")["rcept_no"] == "1"
    assert fact_originals.original(listed[:1], "타인에대한채무보증결정")["rcept_no"] == "2"
    assert fact_originals.original(listed, "유상증자결정") is None
