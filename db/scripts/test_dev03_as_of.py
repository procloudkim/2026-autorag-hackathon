from datetime import date
import json
import sys

import pytest

import dev03_etl
import dev03_evidence


def test_rebuild_forwards_repeatable_company_cutoffs(monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["dev03_evidence", "rebuild", "--as-of", "영풍제지=2023-08-31", "--as-of", "영풍제지=2023-08-17"],
    )

    def rebuild(options):
        assert options.as_of == [("영풍제지", date(2023, 8, 31)), ("영풍제지", date(2023, 8, 17))]
        return {"status": "ok", "as_of": []}

    monkeypatch.setattr(dev03_etl, "rebuild", rebuild)
    assert dev03_evidence.main() == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


@pytest.mark.parametrize("invalid", ["회사", "=2023-08-17", "회사=2023-8-17", "회사=2023-02-30"])
def test_invalid_cutoff_is_rejected_before_public_hydration(monkeypatch, capsys, invalid):
    monkeypatch.setattr(sys, "argv", ["dev03_evidence", "rebuild", "--public-filings", "--as-of", invalid])

    def hydrate(work):
        pytest.fail("invalid input must fail before acquisition")

    monkeypatch.setattr(dev03_evidence, "hydrate_public_filings", hydrate)
    assert dev03_evidence.main() != 0
    assert json.loads(capsys.readouterr().out)["status"] == "failed"


def test_as_of_queries_snapshot_with_scoped_evidence_and_accepts_no_path():
    from dev03_etl import query_as_of

    class Driver:
        def execute_query(self, sql, params, **kwargs):
            assert "RG_ETL_Entity" in sql
            assert params["namespace"] == "audit" and params["snapshot"] == "version"
            assert params["subject"] == "entity-1"
            assert params["cutoff"] == "2023-08-31"
            assert params["allowed_ids"] == params["seed_ids"] == ["earlier"]
            return [], None, None

    responses = query_as_of(
        Driver(), {"namespace": "audit", "snapshot": "version"},
        [{"entity_id": "entity-1", "name": "새회사"}],
        [{"span_id": "earlier", "published_at": date(2023, 8, 18)},
         {"span_id": "later", "published_at": date(2023, 9, 1)}],
        [("새회사", date(2023, 8, 31)), ("미확인", date(2023, 8, 31))],
    )
    assert responses == [
        {"company": "새회사", "cutoff": "2023-08-31", "path_count": 0, "paths": []},
        {"company": "미확인", "cutoff": "2023-08-31", "path_count": 0, "paths": []},
    ]
