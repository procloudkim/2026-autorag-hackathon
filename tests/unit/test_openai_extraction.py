import json
from uuid import uuid4

import httpx

from riskgraph.adapters import openai_extraction


def test_extraction_posts_only_public_excerpts_and_returns_public_metadata(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    key = tmp_path / "openai.key"
    key.write_text(uuid4().hex)
    key.chmod(0o600)
    evidence = [{"span_id": "doc-evidence:0:15", "evidence_id": "doc-evidence", "quote": "공개된 원문 발췌입니다."}]

    def provider(request):
        assert str(request.url) == "https://api.openai.com/v1/responses"
        payload = json.loads(request.content)
        assert json.loads(payload["input"]) == evidence
        assert payload["store"] is False
        assert payload["text"]["format"]["schema"]["properties"]["span_ids"]["items"]["enum"] == [evidence[0]["span_id"]]
        return httpx.Response(200, json={
            "id": uuid4().hex, "model": "gpt-6-luna", "status": "completed", "usage": {"input_tokens": 812, "output_tokens": 43},
            "output": [{"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": json.dumps({"span_ids": [evidence[0]["span_id"]]})}
            ]}],
        })

    client = httpx.Client
    monkeypatch.setattr(openai_extraction.httpx, "Client", lambda **kwargs: client(
        transport=httpx.MockTransport(provider), **kwargs,
    ))
    status, selection, call = openai_extraction.extract(tmp_path, evidence)
    assert status == "responded" and selection == {"span_ids": [evidence[0]["span_id"]]}
    assert call["response_model"] == "gpt-6-luna"
    assert call["http_status"] == 200 and call["elapsed_ms"] >= 0
    assert (call["input_tokens"], call["output_tokens"]) == (812, 43)
    assert key.read_text() not in json.dumps(call)
