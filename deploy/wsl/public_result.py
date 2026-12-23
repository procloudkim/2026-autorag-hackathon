"""Project a normal loopback API result for a single anonymous request."""
import json
import sys
from urllib.request import Request, urlopen
from public_ask import loopback_url
from riskgraph.presentation import public_receipt, traceable_card


def analyze_url() -> str:
    """The legacy analysis route of the private API, on the same base URL as the workspace routes."""
    return loopback_url() + "/analyze"


def present(result):
    etl = result["coverage"]["etl"]
    if etl.get("status") != "ready" or not all(traceable_card(c, etl, result["cutoff"]) for c in result["cards"]):
        raise ValueError("출처 대조 실패")
    receipt = public_receipt(result)
    cards = []
    for card in result["cards"]:
        view = {key: card[key] for key in ("title", "path_kind", "risk_trigger", "potential_impact", "uncertainty") if key in card}
        for group in ("citations", "mitigations"):
            view[group] = [{key: src[key] for key in ("title", "published_at", "source_url", "location", "quote", "evidence_id") if key in src}
                           for src in card.get(group, [])]
        view["edges"] = [{k: edge[k] for k in ("from", "kind", "to", "evidence_id")}
                         for edge in card["graph_path"]["lineage"]]
        cards.append(view)
    return {"status": "complete", "cards": cards, "receipt": receipt, "warnings": result.get("warnings", [])}


if __name__ == "__main__":
    data = sys.stdin.buffer.read(16001)
    if len(data) > 16000:
        raise ValueError("요청 크기 초과")
    request = Request(analyze_url(), data=data, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=123) as response:
        print(json.dumps(present(json.load(response)), ensure_ascii=False))
