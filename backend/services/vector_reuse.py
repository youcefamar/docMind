"""Single-writer experiment for rebuilding a pair of indexes from prior FAISS rows."""

from __future__ import annotations

import hashlib
import json
import os
from importlib.metadata import version
from pathlib import Path

import numpy as np
from models.contracts import ChunkRecord
from services.bm25_index import BM25IndexService
from services.dense_index import DenseIndexError, DenseIndexService


def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def model_key(directory: Path) -> str:
    """Identify local weights, tokenizer, pooling and encoder settings once per load."""
    files = {
        p.relative_to(directory).as_posix(): file_digest(p)
        for p in sorted(directory.rglob("*"))
        if p.is_file() and ".cache" not in p.relative_to(directory).parts
    }
    if not files:
        raise ValueError("Missing embedding artifacts")
    config = {
        "encoder": "qwen3-cpu-unit-l2-v1",
        "batch_size": 8,
        "packages": {
            name: version(name) for name in ("torch", "transformers", "sentence-transformers")
        },
        "files": files,
    }
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def _keys(chunks: list[ChunkRecord]) -> list[str]:
    return [hashlib.sha256(chunk.text.encode()).hexdigest() for chunk in chunks]


class VectorReuse:
    """Keep one row per chunk. Reuse only vectors from a verified committed pair."""

    def __init__(self, dense: DenseIndexService, lexical: BM25IndexService, key: str):
        self.dense = dense
        self.lexical = lexical
        self.path = dense.index_root / "reuse.json"
        self.config = [key, dense.dimension, dense.embedder.model_name]
        self.files = (dense.index_path, dense.mapping_path, lexical.index_path)
        self.keys: list[str] = []
        self.encoded = 0
        self._restore()

    def _restore(self) -> None:
        try:
            manifest = json.loads(self.path.read_text(encoding="utf8"))
            keys = manifest["keys"]
            if (
                manifest["config"] == self.config
                and manifest["files"] == [file_digest(path) for path in self.files]
                and self.dense.chunk_ids == self.lexical.chunk_ids
                and isinstance(keys, list)
                and len(keys) == len(self.dense.chunk_ids)
                and all(isinstance(key, str) for key in keys)
            ):
                self.keys = keys
        except (OSError, KeyError, TypeError, ValueError):
            return

    def current(self, chunks: list[ChunkRecord]) -> bool:
        return self.dense.chunk_ids == [c.id for c in chunks] and self.keys == _keys(chunks)

    def rebuild(self, chunks: list[ChunkRecord]) -> int:
        if not self.dense.model_ready:
            raise DenseIndexError("A loaded embedding model is required.")
        keys = _keys(chunks)
        prior = {key: i for i, key in enumerate(self.keys)}
        missing = {key: chunk.text for key, chunk in zip(keys, chunks) if key not in prior}
        vectors = np.empty((len(keys), self.dense.dimension), dtype=np.float32)
        fresh = {}
        if missing:
            rows = self.dense._normalize(
                self.dense.embedder.generate_embeddings(list(missing.values()))
            )
            if rows.shape != (len(missing), self.dense.dimension):
                raise DenseIndexError("Invalid embedding shape")
            fresh = dict(zip(missing, rows))
        for i, key in enumerate(keys):
            vectors[i] = self.dense.index.reconstruct(prior[key]) if key in prior else fresh[key]

        # If publication stops between replacements, the old manifest no longer
        # validates. A retry must rebuild from SQLite before serving the pair.
        self.keys = []
        self.dense.publish_vectors(chunks, vectors)
        self.lexical.rebuild(chunks)
        manifest = {
            "config": self.config,
            "keys": keys,
            "files": [file_digest(p) for p in self.files],
        }
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(manifest), encoding="utf8")
        os.replace(tmp, self.path)
        self.keys = keys
        self.encoded = len(missing)
        return len(chunks)
