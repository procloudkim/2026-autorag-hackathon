import duckdb
import pytest

from riskgraph.adapters.comparison_graph import RelationTimes
from riskgraph.domain.risk_paths import Step


def test_end_and_replacement_must_be_published_and_inside_the_eligible_sources():
    old = Step("loan", "original", "2023-05-01")
    with duckdb.connect(":memory:") as db:
        times = RelationTimes(db)
        times.record("loan", "original", "2023-05-01", valid_from="2023-05-10")
        times.record("loan", "notice", "2023-06-01", valid_to="2023-05-20")
        times.record("loan", "new", "2023-06-12", replaced_at="2023-06-12")
        sources = ["original", "notice", "new"]
        early = times.known("2023-05-31", sources)["loan"]
        assert early == {"valid_from": "2023-05-10"}
        assert Step(old.relation_id, old.evidence_id, old.published_at, **early).exclusion("2023-05-31") is None
        assert times.known("2023-06-01", sources)["loan"] == {**early, "valid_to": "2023-05-20"}
        assert times.known("2023-06-12", sources)["loan"]["replaced_at"] == "2023-06-12"
        assert times.known("2023-06-30", ["original"])["loan"] == early


def test_conflicting_bounds_without_a_disclosed_replacement_fail_closed():
    with duckdb.connect(":memory:") as db:
        times = RelationTimes(db)
        times.record("loan", "one", "2023-05-01", valid_to="2023-05-25")
        times.record("loan", "two", "2023-05-15", valid_to="2023-05-20")
        with pytest.raises(ValueError):
            times.known("2023-05-20", ["one", "two"])


def test_replacement_date_is_the_publication_date():
    with duckdb.connect(":memory:") as db:
        times = RelationTimes(db)
        with pytest.raises(duckdb.ConstraintException):
            times.record("loan", "new", "2023-06-12", replaced_at="2023-05-01")
