from pathlib import Path

import numpy as np
import pytest
from scripts.profile_updates import open_pair, put
from services.metadata_store import MetadataStore
from services.vector_reuse import model_key
from tests.test_dense_index import KeywordEmbedder


def test_reuse_preserves_sources_and_exact_clean_vectors(tmp_path):
    store = MetadataStore(tmp_path / "docs.sqlite")
    put(store, "a", "Cats")
    put(store, "b", "Cats")
    put(store, "c", "Dogs")
    dense, lexical, reuse = open_pair(tmp_path, store, KeywordEmbedder(), "one")
    reuse.rebuild(store.list_chunks())
    assert reuse.encoded == 2
    assert {h.document_id for h in dense.search("cats", top_k=2)} == {"a", "b"}
    assert len(lexical.search_ids("cats")) == 2

    dense, lexical, reuse = open_pair(tmp_path, store, KeywordEmbedder(), "one")
    assert reuse.current(store.list_chunks())
    put(store, "b", "Rabbits")
    assert not reuse.current(store.list_chunks())
    reuse.rebuild(store.list_chunks())
    assert reuse.encoded == 1
    assert dense.search("rabbits")[0].document_id == "b"
    store.delete_document("a")
    reuse.rebuild(store.list_chunks())
    assert reuse.encoded == 0
    assert not lexical.search_ids("cats")
    reference, _, _ = open_pair(tmp_path / "clean", store, KeywordEmbedder(), None)
    reference.rebuild_from_store()
    assert reference.chunk_ids == dense.chunk_ids == lexical.chunk_ids
    np.testing.assert_array_equal(
        reference.index.reconstruct_n(0, 2), dense.index.reconstruct_n(0, 2)
    )

    _, _, changed = open_pair(tmp_path, store, KeywordEmbedder(), "two")
    assert not changed.current(store.list_chunks())
    changed.rebuild(store.list_chunks())
    assert changed.encoded == 2


def test_model_key_covers_config_and_weights(tmp_path):
    weights = tmp_path / "model.safetensors"
    weights.write_bytes(b"fake weights")
    initial = model_key(tmp_path)
    (tmp_path / "config.json").write_text('{"pooling": "last"}')
    configured = model_key(tmp_path)
    weights.write_bytes(b"other weights")
    assert len({initial, configured, model_key(tmp_path)}) == 3


@pytest.mark.parametrize("filename", ["dense_mapping.json", "bm25.json", "reuse.json"])
def test_interrupted_same_length_rebuild_cannot_reuse_mixed_pair(tmp_path, monkeypatch, filename):
    import os

    store = MetadataStore(tmp_path / "docs.sqlite")
    put(store, "a", "Cats")
    _, _, first = open_pair(tmp_path, store, KeywordEmbedder(), "one")
    first.rebuild(store.list_chunks())
    put(store, "a", "Dogs")
    replace = os.replace

    def interrupt(src, dest):
        if Path(dest).name == filename:
            raise OSError("interrupted")
        replace(src, dest)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            first.rebuild(store.list_chunks())
    dense, lexical, retry = open_pair(tmp_path, store, KeywordEmbedder(), "one")
    assert not retry.current(store.list_chunks())
    retry.rebuild(store.list_chunks())
    assert retry.encoded == 1
    assert dense.search("dogs")[0].score == pytest.approx(1)
    assert not lexical.search_ids("cats")
    assert lexical.search_ids("dogs")[0][0] == dense.chunk_ids[0]


def test_metadata_connection_released_after_transaction(tmp_path):
    import sqlite3

    store = MetadataStore(tmp_path / "test.sqlite")
    with store._connect() as connection:
        connection.execute("SELECT 1")
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_profile_compares_the_same_workload_without_models(tmp_path):
    from scripts.profile_keyword import measure
    from scripts.profile_updates import OPERATIONS, run

    class Meter(KeywordEmbedder):
        count = 0

        def generate_embeddings(self, texts):
            self.count += len(texts)
            return [[1.0, 0.0, 0.0] if "CV-81" in t else [0.0, 1.0, 0.0] for t in texts]

    worker, reuse = {}, {}
    query = [1.0, 0.0, 0.0]
    _, baseline, vectors = run(tmp_path / "base", 4, Meter(), None, query, worker)
    _, candidate, cached = run(tmp_path / "reuse", 4, Meter(), "test", query, reuse)
    assert baseline == candidate
    np.testing.assert_array_equal(vectors, cached)
    assert [worker[op] for op in OPERATIONS] == [4, 1, 5, 0, 4, 0]
    assert [reuse[op] for op in OPERATIONS] == [3, 1, 1, 0, 0, 0]
    assert measure(tmp_path / "keywords", 10, 2)["timing"]["count"] == 2
