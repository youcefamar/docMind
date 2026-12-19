"""Measure isolated index updates against the production worker and a clean rebuild."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import tempfile
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from models.contracts import ChunkRecord, DocumentBlock, DocumentRecord
from scripts.profile_metrics import _rss_mb, _summarize
from services.bm25_index import BM25IndexService
from services.dense_index import DenseIndexService
from services.embedder import QwenEmbeddingService
from services.metadata_store import MetadataStore
from services.vector_reuse import VectorReuse, model_key

BASE = "Conveyor CV-81 inspection records are stored in cabinet C2."
EDIT = "Conveyor CV-81 inspection records are stored in cabinet D9."
QUERY = "Where are the CV-81 conveyor inspection records?"
DUPLICATE = "Report missing documents to the workshop supervisor."
OPERATIONS = ("initial", "add", "edit", "unchanged", "delete", "restart")


class Meter(QwenEmbeddingService):
    count = 0

    def generate_embeddings(self, texts):
        self.count += len(texts)
        return super().generate_embeddings(texts)


def corpus(n: int) -> dict[str, str]:
    return {
        "000": BASE,
        "001": DUPLICATE,
        "002": DUPLICATE,
        **{
            f"{i:03}": f"Unit HX-{i:03} spare parts are held on shelf {i} in the east depot."
            for i in range(3, n + 1)
        },
    }


def put(store: MetadataStore, doc_id: str, text: str) -> None:
    # Deterministic chunk fixtures bypass ingestion so duplicate text can have
    # separate provenance. Each synthetic original also has a unique header.
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    raw = (doc_id + "\n" + text).encode()
    store.save_document(
        DocumentRecord(
            id=doc_id,
            filename=doc_id + ".txt",
            sha256=hashlib.sha256(raw).hexdigest(),
            size_bytes=len(raw),
            created_at=now,
            updated_at=now,
            chunk_count=1,
            total_pages=1,
        )
    )
    fields = dict(document_id=doc_id, location_type="page", location_value="1", text=text)
    block = DocumentBlock(id=doc_id + ":page:1", **fields)
    chunk = ChunkRecord(
        id=doc_id + "_p1_c0",
        block_id=block.id,
        chunk_index=0,
        token_count=len(text.split()),
        **fields,
    )
    store.replace_content(doc_id, [block], [chunk])


def open_pair(root, store, model, key):
    dense = DenseIndexService(root / "fast", model, store)
    lexical = BM25IndexService(root / "quality", store)
    reuse = VectorReuse(dense, lexical, key) if key else None
    return dense, lexical, reuse


def run(root, n, model, key, query, counts):
    store = MetadataStore(root / "metadata.sqlite")
    source = corpus(n)
    for doc_id, text in list(source.items())[:-1]:
        put(store, doc_id, text)
    dense, lexical, reuse = open_pair(root, store, model, key)
    samples, rankings = {}, {}
    for op in OPERATIONS:
        if op == "add":
            put(store, f"{n:03}", source[f"{n:03}"])
        elif op == "edit":
            put(store, "000", EDIT)
        elif op == "delete":
            store.delete_document("001")
        model.count = 0
        start = perf_counter()
        if op == "restart":
            dense, lexical, reuse = open_pair(root, store, model, key)
            if reuse and not reuse.current(store.list_chunks()):
                raise RuntimeError("Unverified snapshot after restart")
        elif op == "unchanged":
            digest = hashlib.sha256(("000\n" + EDIT).encode()).hexdigest()
            if not store.find_by_hash(digest):
                raise RuntimeError("Unchanged input lost")
        elif reuse:
            reuse.rebuild(store.list_chunks())
        else:
            if op == "add":
                dense.upsert_document(f"{n:03}")
            else:
                dense.rebuild_from_store()
            lexical.rebuild_from_store()
        samples[op] = (perf_counter() - start) * 1000
        counts[op] = model.count
        chunks = store.list_chunks()
        if dense.chunk_ids != lexical.chunk_ids or dense.chunk_ids != [c.id for c in chunks]:
            raise RuntimeError("Index provenance mismatch")
        hits = dense.search_vector(query, top_k=5)
        rankings[op] = [h.chunk_id for h in hits]
        if not hits or hits[0].document_id != "000" or hits[0].text != chunks[0].text:
            raise RuntimeError(f"Wrong source for {op}")
        if (
            lexical.search_ids("D9" if op not in ("initial", "add") else "C2", top_k=1)[0][0]
            != chunks[0].id
        ):
            raise RuntimeError("Stale lexical match")
    start = perf_counter()
    matches = store.keyword_ids("CV-81", None, 5)
    samples["keyword"] = (perf_counter() - start) * 1000
    if matches != [chunks[0].id]:
        raise RuntimeError("Wrong keyword match")
    return samples, rankings, dense.index.reconstruct_n(0, n)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--sizes", type=int, nargs="+", default=[4, 8, 16])
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if min(args.sizes) < 4 or args.repetitions < 1:
        parser.error("Use at least four chunks and one repetition")
    import numpy as np
    import torch

    torch.set_num_threads(4)
    started = perf_counter()
    key = model_key(args.model)
    hashed = perf_counter()
    model = Meter()
    model.load_local_model(str(args.model.resolve()))
    loaded = perf_counter()
    if not model.is_ready:
        raise RuntimeError("Local model required")
    query = model.generate_embeddings([QUERY])[0]
    report = dict(
        experiment="updates-v1",
        cpu=platform.processor(),
        os=platform.platform(),
        python=platform.python_version(),
        threads=torch.get_num_threads(),
        key=key,
        versions={
            k: version(k) for k in ("torch", "sentence-transformers", "transformers", "faiss-cpu")
        },
        hash_ms=(hashed - started) * 1000,
        load_ms=(loaded - hashed) * 1000,
        sizes={},
    )
    for n in args.sizes:
        groups = {"worker": [], "reuse": []}
        counts = {"worker": {}, "reuse": {}}
        overlaps, errors = [], []
        for rep in range(args.repetitions):
            pair = {}
            for arm in list(groups) if rep % 2 == 0 else list(reversed(groups)):
                with tempfile.TemporaryDirectory() as tmp:
                    samples, ranks, matrix = run(
                        Path(tmp), n, model, key if arm == "reuse" else None, query, counts[arm]
                    )
                    pair[arm] = (ranks, matrix)
                    groups[arm].append(samples)
            for op in OPERATIONS:
                a, b = (set(pair[arm][0][op]) for arm in groups)
                overlaps.append(len(a & b) / len(a))
            errors.append(float(np.max(np.abs(pair["worker"][1] - pair["reuse"][1]))))
        report["sizes"][n] = dict(
            manifest=hashlib.sha256(
                json.dumps([corpus(n), EDIT, QUERY, OPERATIONS]).encode()
            ).hexdigest(),
            encoded=counts,
            samples_ms=groups,
            min_top5_overlap=min(overlaps),
            max_abs_delta=max(errors),
            summary={
                arm: {op: _summarize(row[op] for row in rows) for op in (*OPERATIONS, "keyword")}
                for arm, rows in groups.items()
            },
        )
    report["peak_process_mib"] = _rss_mb()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
