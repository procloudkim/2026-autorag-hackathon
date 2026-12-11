from riskgraph.adapters import openai_proposal


def test_pick_offers_numbered_candidates_and_reads_back_a_position_or_none(monkeypatch):
    asked = []

    def fake(key, instructions, payload, name, schema):
        asked.append((payload, schema["properties"]["choice"]["enum"]))
        return {"choice": "1"}, {"http_status": 200}

    monkeypatch.setattr(openai_proposal, "ask", fake)
    assert openai_proposal.pick("k", "보증 금액은?", ["가", "나"]) == (1, {"http_status": 200})
    assert asked == [({"question": "보증 금액은?", "candidates": {"0": "가", "1": "나"}}, ["0", "1", "none"])]
    monkeypatch.setattr(openai_proposal, "ask", lambda *arguments: ({"choice": "none"}, {"http_status": 200}))
    assert openai_proposal.pick("k", "날씨", ["가"])[0] is None
    monkeypatch.setattr(openai_proposal, "ask", lambda *arguments: (None, {"http_status": 500}))
    assert openai_proposal.pick("k", "보증", ["가"]) == (None, {"http_status": 500})
