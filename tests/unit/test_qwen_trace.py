import json
from types import SimpleNamespace
from uuid import uuid4

import httpx

from riskgraph.adapters import qwen


def test_provider_call_trace_keeps_public_metadata_only(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    files = {
        "qwen.key": uuid4().hex,
        "provider.json": json.dumps({
            "base_url": "https://api.maas.aliyuncs.com/compatible-mode/v1",
            "model": "qwen-test-alias",
        }),
    }
    for name, contents in files.items():
        path = tmp_path / name
        path.write_text(contents, encoding="utf-8")
        path.chmod(0o600)
    provider_response = {
        "model": "qwen-test-version", "id": uuid4().hex, "usage": {"prompt_tokens": 530, "completion_tokens": 27},
        "choices": [{"message": {"role": "assistant", "content": '```json\n{"status":"abstain","claims":[]}\n```'}}],
    }

    def provider(request):
        assert request.headers["Authorization"] == "Bearer " + files["qwen.key"]
        return httpx.Response(200, json=provider_response)

    real_client = httpx.Client
    monkeypatch.setattr(qwen.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(provider), **kw))
    status, _, call = qwen.generate(tmp_path, "회사", "2023-01-01", "조건은?", [
        SimpleNamespace(evidence_id="ref", quote="공개 자료에서 확인한 인용 문장입니다."),
    ])
    assert status == "responded"
    assert call["response_model"] == "qwen-test-version"
    assert call["purpose"] == "grounded_evidence_generation"
    assert call["http_status"] == 200
    assert call["started_at"].endswith("Z") and call["elapsed_ms"] >= 0
    assert (call["input_tokens"], call["output_tokens"]) == (530, 27)
    trace = json.dumps(call)
    assert files["qwen.key"] not in trace
    assert provider_response["id"] not in trace
    assert "maas.aliyuncs.com" not in trace


def test_worker_deadline_returns_a_distinct_status_without_exposing_input(monkeypatch):
    import subprocess

    def timeout(*args, **options):
        assert options["timeout"] == 35
        raise subprocess.TimeoutExpired("worker", 35, output=b"private incomplete response")

    monkeypatch.setattr(subprocess, "run", timeout)
    status, answer, call = qwen.generate_in_worker("회사", "2023-01-01", "조건은?", [])
    assert status == "unverified_worker_timeout"
    assert answer is None
    assert call is None
