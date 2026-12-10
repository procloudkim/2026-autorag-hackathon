"""Serve workspace reads from the active ETL snapshot, verified once per snapshot."""

import json
from pathlib import Path
from threading import Lock

from riskgraph.adapters import analysis_runtime
from riskgraph.application.analysis import AnalysisUnavailable, ETLNotReady, Evidence


class LocalWorkspacePorts:
    _lock = Lock()
    _verified: tuple[tuple[str, str], list[Evidence], dict] | None = None
    _index: tuple[tuple[int, int], dict] | None = None

    def __init__(self):
        self.metadata = {"status": "not_ready"}

    def etl(self) -> dict:
        return self.metadata

    def evidence(self) -> list[Evidence]:
        try:
            active = analysis_runtime.active_snapshot()
            identity = (active.namespace, active.snapshot)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ETLNotReady from exc
        owner = type(self)
        with owner._lock:
            verified = owner._verified
            if verified is None or verified[0] != identity:
                ports = analysis_runtime.LocalAnalysisPorts()
                rows = ports.evidence()
                metadata = dict(ports.etl())
                verified = ((metadata["namespace"], metadata["run_id"]), rows, metadata)
                owner._verified = verified
        self.metadata = dict(verified[2])
        return list(verified[1])

    def disclosure_index(self) -> dict:
        """Market-wide filing list metadata collected by db/scripts/disclosure_index.py."""
        path = Path(__file__).resolve().parents[3] / "db/seed/opendart-disclosure-index.json"
        owner = type(self)
        try:
            status = path.stat()
            signature = (status.st_mtime_ns, status.st_size)
            with owner._lock:
                if owner._index is None or owner._index[0] != signature:
                    owner._index = (signature, json.loads(path.read_text(encoding="utf-8")))
                return owner._index[1]
        except (OSError, ValueError) as exc:
            raise AnalysisUnavailable from exc

    def issuers(self) -> dict[str, tuple[str, str]]:
        try:
            catalog = analysis_runtime.ROOT / "data/filing-recipe/source-catalog.jsonl"
            rows = map(json.loads, catalog.read_text(encoding="utf-8").splitlines())
            return {row["filing_company"]: (row["dart_corp_code"], row["cutoff"]) for row in rows
                    if row["time_partition"] == "as_of" and row["parts"]}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise AnalysisUnavailable from exc
