import json

import case_sample


def test_asset_fifths_are_cut_within_the_market_a_company_was_on_at_year_end(tmp_path, monkeypatch):
    monkeypatch.setattr(case_sample, "FINANCIALS", tmp_path)
    (tmp_path / "2022.json").write_text(json.dumps({f"k{n}": n * 10 for n in range(1, 6)} | {"y1": 5, "y2": 50_000}))
    rows = [{"dart_corp_code": code, "company": code, "stock_code": "000000", "market": "K", "title": "기업설명회(IR)개최",
             "receipt_no": f"20220302{digit}0000{n}", "published_at": "2022-03-02"}
            for n, (code, digit) in enumerate([(f"k{n}", "9") for n in range(1, 6)] + [("y1", "8"), ("y2", "8"), ("unknown", "9")])]
    rows.append({"dart_corp_code": "k1", "company": "k1", "stock_code": "000000", "market": "K", "title": "횡령ㆍ배임혐의발생",
                 "receipt_no": "20230302900009", "published_at": "2023-03-02"})
    companies = case_sample.profiles(rows)
    assert [companies[f"k{n}"]["bands"][2022] for n in range(1, 6)] == [0, 1, 2, 3, 4]   # five KOSDAQ companies, one per fifth
    assert (companies["y1"]["bands"][2022], companies["y2"]["bands"][2022]) == (0, 2)    # the main board is cut on its own
    assert companies["unknown"]["bands"][2022] == -1
    assert companies["k1"]["first_event_day"] == "2023-03-02" and companies["k2"]["first_event_day"] is None
