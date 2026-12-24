"""How close the item names of the fact store are in meaning to a question.

db/scripts/item_vectors.py computes the vectors of the names once; only the question is embedded when it is asked.
The model runs on the processor from the local cache, so neither a question nor a name leaves the computer."""

from functools import lru_cache
from pathlib import Path
from threading import Lock

MODEL, REVISION = "Qwen/Qwen3-Embedding-0.6B", "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
QUERIES = Path(__file__).resolve().parents[3] / "db/duckdb/queries"
LOADING = Lock()  # two loads at the same time mix up the number type that torch keeps for the whole process


def vector_file(store: Path) -> Path:
    """The model's version is part of the name, because vectors of two versions cannot be compared."""
    return store.with_name(f"{store.stem}.vectors-{REVISION[:8]}.duckdb")


@lru_cache(maxsize=1)
def model():
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(1)  # one short text gains nothing from more, and on a busy computer the threads wait for each other
    return SentenceTransformer(MODEL, revision=REVISION, device="cpu", local_files_only=True, trust_remote_code=False,
                               model_kwargs={"dtype": torch.bfloat16})


def embed(texts: list[str], question: bool = False) -> list[list[float]]:
    with LOADING:
        loaded = model()
    return loaded.encode(texts, prompt_name="query" if question else None, batch_size=1, normalize_embeddings=True,
                         show_progress_bar=False, convert_to_tensor=True).float().tolist()


def nearness(store: Path):
    """(question, names) -> the cosine of each name. None when a name has no vector, the model is not installed or
    the vectors cannot be read, as while they are being computed: they are optional, and letters alone still answer."""
    query = lambda name: (QUERIES / f"{name}.sql").read_text(encoding="utf-8")  # noqa: E731

    def near(question: str, names: list[str]) -> list[float] | None:
        import duckdb

        if not vector_file(store).is_file():
            return None
        try:
            with duckdb.connect(str(vector_file(store)), read_only=True) as vectors:
                known, = vectors.execute(query("item_vector_names"), {"names": names}).fetchone()
                if known < len(set(names)):
                    return None
                asked, = embed([question], question=True)
                found = dict(vectors.execute(query("item_nearness"), {"names": names, "question": asked}).fetchall())
        except (ImportError, OSError, duckdb.Error):
            return None
        return [found[name] for name in names]

    return near
