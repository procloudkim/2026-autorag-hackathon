import pytest
from public_result import present


def test_rejects_untraceable_card():
    with pytest.raises(ValueError):
        present({"cutoff": "2019-07-10", "cards": [{}], "coverage": {"etl": {"status": "ready", "namespace": "test", "run_id": "example"}}})


def test_analyze_url_defaults_to_the_service_port(monkeypatch):
    from public_result import analyze_url
    monkeypatch.delenv("RISKGRAPH_LOOPBACK_URL", raising=False)
    assert analyze_url() == "http://127.0.0.1:18081/analyze"


def test_analyze_url_follows_the_simulator_switch(monkeypatch):
    from public_result import analyze_url
    monkeypatch.setenv("RISKGRAPH_LOOPBACK_URL", "http://127.0.0.1:18999")
    assert analyze_url() == "http://127.0.0.1:18999/analyze"


@pytest.mark.parametrize("base", ["https://127.0.0.1:18999", "http://example.com", "http://user@127.0.0.1:1", "http://127.0.0.1:1/x"])
def test_analyze_url_never_leaves_this_host(monkeypatch, base):
    from public_result import analyze_url
    monkeypatch.setenv("RISKGRAPH_LOOPBACK_URL", base)
    with pytest.raises(ValueError):
        analyze_url()
