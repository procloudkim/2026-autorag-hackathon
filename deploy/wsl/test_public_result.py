import pytest
from public_result import present


def test_rejects_untraceable_card():
    with pytest.raises(ValueError):
        present({"cutoff": "2019-07-10", "cards": [{}], "coverage": {"etl": {"status": "ready", "namespace": "test", "run_id": "example"}}})
