"""Time keyword scans of isolated synthetic SQLite catalogs without loading models."""

from __future__ import annotations

import hashlib
import json
import platform
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from models.contracts import ChunkRecord, DocumentBlock, DocumentRecord
from scripts.profile_metrics import _rss_mb, _summarize
from services.metadata_store import MetadataStore


def measure(root: Path, n: int, repetitions: int = 20) -> dict:
    store = MetadataStore(root / "catalog.sqlite")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    chunks = []
    manifest = hashlib.sha256()
    for i in range(n):
        text = (f"Workshop log {i:05d} " + "Maintenance record. " * 30)[:600]
        if i == n - 1:
            text = text[:-6] + "MN-047"
        manifest.update(text.encode())
        chunks.append(
            ChunkRecord(
                id=str(i),
                document_id="log",
                text=text,
                block_id="body",
                chunk_index=i,
                token_count=len(text.split()),
                location_type="page",
                location_value="1",
            )
        )
    store.save_document(
        DocumentRecord(
            id="log",
            filename="log.txt",
            category="Operations",
            sha256=manifest.hexdigest(),
            size_bytes=n * 600,
            created_at=now,
            updated_at=now,
            chunk_count=n,
            total_pages=1,
        )
    )
    block = DocumentBlock(
        id="body", document_id="log", text=chunks[0].text, location_type="page", location_value="1"
    )
    store.replace_content("log", [block], chunks)
    del chunks
    durations = []
    for _ in range(repetitions + 1):
        start = perf_counter()
        hits = store.keyword_ids("MN-047", frozenset(["Operations"]), 5)
        durations.append((perf_counter() - start) * 1000)
        if hits != [str(n - 1)]:
            raise RuntimeError("Missing or spurious identifier match")
    return dict(
        manifest=manifest.hexdigest(),
        timing=_summarize(durations[1:]),
        samples_ms=durations[1:],
        peak_process_mib=_rss_mb(),
    )


def main():
    report = {"experiment": "keyword-v1", "cpu": platform.processor(), "sizes": {}}
    for size in (100, 1000, 10000):
        with tempfile.TemporaryDirectory() as tmp:
            report["sizes"][size] = measure(Path(tmp), size)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
