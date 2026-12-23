"""Ask the loopback workspace API for one anonymous public request and print the public projection.

The worker pipes {"company", "cutoff", "question"} on stdin. Nothing but the projected JSON is printed, and any
failure ends with a non-zero exit code and no output, so that no internal detail can reach the mailbox.
"""
import json
import os
import sys
from datetime import date
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

LOOPBACK_URL = "http://127.0.0.1:18081"
MAX_REQUEST_BYTES = 16000
TIMEOUT_SECONDS = 123
PUBLIC_FIELDS = ("company", "as_of", "display", "withheld_reason", "cards", "warnings", "summary", "receipt")
SOURCE_LISTS = {"citations", "mitigations", "retrieved_sources", "verified_evidence"}


def valid_day(value) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def published_after(value, day: str) -> bool:
    """True when any publication date below `value` is not a plain day on or before `day`."""
    if isinstance(value, list):
        return any(published_after(item, day) for item in value)
    if not isinstance(value, dict):
        return False
    for field, item in value.items():
        if field in SOURCE_LISTS and (
            not isinstance(item, list) or any(not isinstance(row, dict) or not valid_day(row.get("published_at")) for row in item)
        ):
            return True
        if field == "published_at" or field.endswith("_published_at"):
            if item is not None and not (valid_day(item) and item <= day):
                return True
        elif published_after(item, day):
            return True
    return False


def project(answer) -> dict:
    """Keep the public top-level fields of a workspace ask answer. The question never leaves this host."""
    if not isinstance(answer, dict) or any(field not in answer for field in PUBLIC_FIELDS):
        raise ValueError("answer")
    view = {field: answer[field] for field in PUBLIC_FIELDS}
    if not isinstance(view["company"], str) or not valid_day(view["as_of"]):
        raise ValueError("answer")
    if not isinstance(view["cards"], list) or not isinstance(view["warnings"], list):
        raise ValueError("answer")
    if not isinstance(view["summary"], dict) or not isinstance(view["receipt"], dict):
        raise ValueError("answer")
    if view["display"] == "withheld":
        view["cards"] = []
    elif view["display"] != "cards":
        raise ValueError("answer")
    if published_after(view, view["as_of"]):
        raise ValueError("answer")
    return view


def ask_payload(raw: bytes) -> bytes:
    """Turn the worker job input into the body of POST /api/v1/ask."""
    if len(raw) > MAX_REQUEST_BYTES:
        raise ValueError("request")
    try:
        job = json.loads(raw)
    except ValueError:
        raise ValueError("request") from None
    if not isinstance(job, dict) or set(job) != {"company", "cutoff", "question"}:
        raise ValueError("request")
    if not all(isinstance(job[field], str) for field in ("company", "cutoff", "question")):
        raise ValueError("request")
    body = {"company": job["company"], "as_of": job["cutoff"], "question": job["question"]}
    return json.dumps(body, ensure_ascii=False).encode("utf-8")


def loopback_url() -> str:
    """The private API base URL. The override exists for the local simulator and must stay on this host."""
    base = (os.environ.get("RISKGRAPH_LOOPBACK_URL") or LOOPBACK_URL).rstrip("/")
    parts = urlsplit(base)
    if parts.scheme != "http" or parts.hostname not in ("127.0.0.1", "localhost") or parts.username or parts.path or parts.query:
        raise ValueError("loopback")
    return base


def main() -> int:
    try:
        payload = ask_payload(sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1))
        sent = json.loads(payload)
        request = Request(loopback_url() + "/api/v1/ask", data=payload, headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            view = project(json.load(response))
        if view["company"] != sent["company"] or view["as_of"] != sent["as_of"]:
            raise ValueError("answer")
        sys.stdout.write(json.dumps(view, ensure_ascii=False))
    except Exception:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
