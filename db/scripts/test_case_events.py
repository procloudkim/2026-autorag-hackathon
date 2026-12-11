import case_events

# Cases recalled independently of the collection, by stock code because several were renamed since.
# If one goes missing, a whole class of companies was probably dropped (delisted firms were, once).
KNOWN = {"048260": "embezzlement", "012200": "embezzlement", "020560": "embezzlement", "003620": "rehabilitation",
         "078130": "rehabilitation", "377460": "rehabilitation", "033340": "rehabilitation",
         "136510": "unfaithful_disclosure", "215090": "unfaithful_disclosure", "950160": "delisting_cause"}


def test_known_watch_companies_are_in_the_collected_list():
    import json

    collected = json.loads(case_events.TARGET.read_text(encoding="utf-8"))
    kinds = {entry["stock_code"]: set(entry["events"]) for entry in collected.values()}
    assert {code: kind for code, kind in KNOWN.items() if kind not in kinds.get(code, set())} == {}
