from concurrent.futures import ThreadPoolExecutor
from time import sleep

import duckdb
import fact_build
import item_vectors
import pytest
from test_fact_build import GUARANTEE, row, zipped

from riskgraph.adapters import analysis_runtime, item_meaning

QUESTION = "보증 서준 돈"
FILINGS = [row(receipt, "타인에대한채무보증결정", published_at="2023-08-18") for receipt in ("1", "2")]


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A fact store made of one filing and an embedding that needs no model: names with 금액 lie closest to the question."""
    path, asked, text = tmp_path / "facts.duckdb", [], GUARANTEE.format(creditor="농협은행")
    (tmp_path / "1.zip").write_bytes(zipped(text))
    (tmp_path / "2.zip").write_bytes(zipped(text.replace("2. 채권자", "2. 채무자")))
    fact_build.build(FILINGS[:1], tmp_path, path)

    def embed(texts, question=False):
        asked.append((list(texts), question))
        return [[0.6, 0.8] + [0.0] * 1022 if question else [float("금액" not in text), float("금액" in text)] + [0.0] * 1022 for text in texts]

    monkeypatch.setattr(item_meaning, "embed", embed)
    return path, asked


def with_a_new_item(path):
    fact_build.build(FILINGS, path.parent, path)


def test_each_name_gets_one_vector_and_a_second_run_adds_only_new_names(store):
    path, asked = store
    names = item_vectors.item_names(path)
    assert item_vectors.compute(path, processes=0) == len(names) == 3
    assert sorted(name for texts, _ in asked for name in texts) == names
    assert item_vectors.compute(path, processes=0) == 0 and len(asked) == 1
    with_a_new_item(path)
    assert item_vectors.compute(path, processes=0) == 1 and "채무자" in asked[-1][0][0]


def test_the_names_are_compared_with_the_question(store):
    path, asked = store
    item_vectors.compute(path, processes=0)
    names = item_vectors.item_names(path)
    assert item_meaning.nearness(path)(QUESTION, names) == pytest.approx([0.8 if "금액" in name else 0.6 for name in names])
    assert asked[-1] == ([QUESTION], True)


def test_a_name_without_a_vector_or_a_missing_file_leaves_the_letters_alone(store, monkeypatch):
    path, asked = store
    near, names = item_meaning.nearness(path), item_vectors.item_names(path)
    assert near(QUESTION, names) is None
    item_vectors.compute(path, processes=0)
    assert near(QUESTION, [*names, "새 항목"]) is None and len(asked) == 1  # the question is not even embedded

    def not_installed(*_, **__):
        raise OSError("the model is not in the local cache")

    monkeypatch.setattr(item_meaning, "embed", not_installed)
    assert near(QUESTION, names) is None


def test_the_letters_still_answer_while_the_vectors_are_being_written(store):
    path, _ = store
    item_vectors.compute(path, processes=0)
    near, names = item_meaning.nearness(path), item_vectors.item_names(path)
    with duckdb.connect(str(item_meaning.vector_file(path))):  # the script holds the file for as long as it computes
        assert near(QUESTION, names) is None
    item_meaning.vector_file(path).write_bytes(b"a copy that broke off")
    assert near(QUESTION, names) is None


def test_two_questions_at_the_same_time_load_the_model_one_after_the_other(monkeypatch):
    loading, together = [], []

    def load():
        loading.append(1)
        together.append(len(loading))
        sleep(0.05)
        loading.pop()
        raise OSError("no model is needed to see who loads it when")

    monkeypatch.setattr(item_meaning, "model", load)
    with ThreadPoolExecutor(4) as threads:
        assert all(isinstance(done.exception(), OSError) for done in [threads.submit(item_meaning.embed, ["가"]) for _ in range(4)])
    assert together == [1, 1, 1, 1]


def test_a_store_counts_as_covered_only_when_every_item_name_has_a_vector(store):
    path, _ = store
    item_vectors.compute(path, processes=0)
    assert item_vectors.covered(path)
    with_a_new_item(path)
    assert not item_vectors.covered(path)


def test_vectors_of_another_model_version_are_not_used(store, monkeypatch):
    path, _ = store
    item_vectors.compute(path, processes=0)
    monkeypatch.setattr(item_meaning, "REVISION", "another-version")
    assert item_meaning.nearness(path)(QUESTION, item_vectors.item_names(path)) is None


def test_the_product_reads_the_vectors_next_to_its_fact_store(store, monkeypatch):
    path, _ = store
    item_vectors.compute(path, processes=0)
    monkeypatch.setattr(analysis_runtime, "ROOT", path.parent)
    monkeypatch.setenv("RISKGRAPH_FACTS", path.name)
    assert len(analysis_runtime.LocalAnalysisPorts().near(QUESTION, item_vectors.item_names(path))) == 3
