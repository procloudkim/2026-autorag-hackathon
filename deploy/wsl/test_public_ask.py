import io
import json

import public_ask
import pytest
from public_ask import ask_payload, loopback_url, project


def answer(**patch):
    body = {
        "company": "신라젠", "as_of": "2019-07-10", "question": "조건은?", "display": "cards", "withheld_reason": None,
        "cards": [{"title": "전환사채", "citations": [{"published_at": "2019-07-10"}]}], "warnings": [],
        "summary": {"eligible": 3}, "receipt": {"coverage": {"openai": {"call": None}, "qwen": {"call": None}}},
    }
    body.update(patch)
    return body


def test_project_keeps_only_the_public_fields():
    view = project(answer(debug={"path": "internal"}, coverage={"raw": True}))
    assert list(view) == ["company", "as_of", "display", "withheld_reason", "cards", "warnings", "summary", "receipt"]
    assert view["cards"] == answer()["cards"]


def test_project_drops_the_question():
    assert "question" not in project(answer())
    assert "조건은?" not in json.dumps(project(answer()), ensure_ascii=False)


def test_withheld_answers_keep_no_cards():
    view = project(answer(display="withheld", withheld_reason="표시를 보류합니다.", cards=[{"title": "남으면 안 되는 카드"}]))
    assert view["cards"] == []
    assert view["withheld_reason"] == "표시를 보류합니다."


@pytest.mark.parametrize("broken", [
    answer(display="raw"), answer(cards="text"), answer(cards=None), answer(warnings="text"), answer(summary=[]),
    answer(receipt=None), answer(company=7), answer(as_of=None),
    {key: value for key, value in answer().items() if key != "receipt"}, ["not", "an", "object"], None,
])
def test_project_refuses_unexpected_shapes(broken):
    with pytest.raises(ValueError):
        project(broken)


def test_project_refuses_a_citation_after_the_day():
    with pytest.raises(ValueError):
        project(answer(cards=[{"citations": [{"published_at": "2019-07-11"}]}]))
    with pytest.raises(ValueError):
        project(answer(cards=[{"graph_path": {"lineage": [{"published_at": "2019-07-10T09:00:00"}]}}]))


def test_receipt_sources_use_the_same_publication_boundary_as_cards():
    def with_date(day):
        return answer(receipt={"coverage": {"autorag": {"retrieved_sources": [{"published_at": day}]}}})

    assert project(with_date("2019-07-10"))["cards"]
    for day in ("2019-07-11", "2019-02-30"):
        with pytest.raises(ValueError):
            project(with_date(day))


@pytest.mark.parametrize("field", ["citations", "mitigations", "retrieved_sources", "verified_evidence"])
def test_undated_sources_cannot_be_displayed(field):
    for entry in [{}, {"published_at": None}]:
        with pytest.raises(ValueError):
            project(answer(receipt={"coverage": {field: [entry]}}))


def test_ask_payload_renames_cutoff_and_refuses_other_input():
    job = {"company": "신라젠", "cutoff": "2019-07-10", "question": "조건은?"}
    assert json.loads(ask_payload(json.dumps(job).encode())) == {"company": "신라젠", "as_of": "2019-07-10", "question": "조건은?"}
    for bad in (b"", b"[]", b"{", json.dumps({**job, "extra": 1}).encode(), json.dumps({"company": "신라젠"}).encode(),
                json.dumps({**job, "question": 7}).encode(), json.dumps({**job, "question": "q" * 16001}).encode()):
        with pytest.raises(ValueError):
            ask_payload(bad)


def test_loopback_url_accepts_only_local_http(monkeypatch):
    monkeypatch.delenv("RISKGRAPH_LOOPBACK_URL", raising=False)
    assert loopback_url() == public_ask.LOOPBACK_URL
    monkeypatch.setenv("RISKGRAPH_LOOPBACK_URL", "http://127.0.0.1:18190/")
    assert loopback_url() == "http://127.0.0.1:18190"
    for bad in ("file:///etc/passwd", "https://example.invalid", "http://example.invalid:80", "http://127.0.0.1:18081/path",
                "http://user@127.0.0.1:18081", "ftp://127.0.0.1"):
        monkeypatch.setenv("RISKGRAPH_LOOPBACK_URL", bad)
        with pytest.raises(ValueError):
            loopback_url()


class FakeStdin:
    def __init__(self, data):
        self.buffer = io.BytesIO(data)


def run_main(monkeypatch, capsys, stdin, respond):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"], seen["data"], seen["timeout"] = request.full_url, json.loads(request.data), timeout
        return io.BytesIO(json.dumps(respond(), ensure_ascii=False).encode())

    monkeypatch.delenv("RISKGRAPH_LOOPBACK_URL", raising=False)
    monkeypatch.setattr(public_ask, "urlopen", fake_urlopen)
    monkeypatch.setattr(public_ask.sys, "stdin", FakeStdin(stdin))
    code = public_ask.main()
    captured = capsys.readouterr()
    return code, captured, seen


def test_main_posts_to_the_loopback_ask_route_and_prints_the_projection(monkeypatch, capsys):
    job = json.dumps({"company": "신라젠", "cutoff": "2019-07-10", "question": "조건은?"}).encode()
    code, captured, seen = run_main(monkeypatch, capsys, job, answer)
    assert code == 0
    assert seen["url"] == public_ask.LOOPBACK_URL + "/api/v1/ask"
    assert seen["data"] == {"company": "신라젠", "as_of": "2019-07-10", "question": "조건은?"}
    assert json.loads(captured.out) == project(answer())
    assert captured.err == ""


def test_main_fails_quietly(monkeypatch, capsys):
    job = json.dumps({"company": "신라젠", "cutoff": "2019-07-10", "question": "조건은?"}).encode()

    def explode():
        raise RuntimeError("internal detail /home/secret")

    for stdin, respond in ((job, explode), (job, lambda: answer(as_of="2019-07-11")), (job, lambda: answer(company="태영건설")),
                           (b"x" * 16001, answer), (job, lambda: {"detail": "분석 서비스를 사용할 수 없습니다."})):
        code, captured, _ = run_main(monkeypatch, capsys, stdin, respond)
        assert code != 0
        assert captured.out == "" and captured.err == ""
