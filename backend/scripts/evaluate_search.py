"""Run the v2 synthetic search benchmark offline in a temporary catalog."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from importlib.metadata import version
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "evaluation" / "v2"


def fixture(name: str, text: str) -> bytes:
    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation

    stream = BytesIO()
    suffix = Path(name).suffix
    if suffix == ".txt":
        return text.encode()
    if suffix == ".docx":
        doc = Document()
        doc.add_paragraph(text)
    elif suffix == ".pptx":
        doc = Presentation()
        doc.slides.add_slide(doc.slide_layouts[0]).shapes.title.text = text
    elif suffix == ".xlsx":
        doc = Workbook()
        doc.active.append(text.split(" | "))
    else:
        raise ValueError(name)
    doc.save(stream)
    return stream.getvalue()


def build(root, documents, model):
    from services.bm25_index import BM25IndexService
    from services.dense_index import DenseIndexService
    from services.ingestion import DocumentIngestionService
    from services.quality_retriever import QualityRetriever

    ingestion = DocumentIngestionService(root)
    catalog = ingestion.metadata_store
    names, chunks = {}, []
    for name in sorted(documents):
        result = ingestion.ingest(name, fixture(name, documents[name]["text"]))
        rows = catalog.get_chunks(result.document.id)
        if len(rows) != 1:
            raise ValueError(f"{name} must yield exactly one passage")
        names[rows[0].id] = name
        chunks.extend(rows)
    dense = DenseIndexService(root / "dense", model, catalog)
    bm25 = BM25IndexService(root / "lexical", catalog)
    dense.rebuild(chunks)
    bm25.rebuild(chunks)
    return QualityRetriever(dense, bm25), names


def evaluate(engine, names, case, llm=None):
    from services.llm import validate_citations

    query = case["query"]
    dense = engine.dense_index
    hybrid = engine.search(query, final_k=5, candidate_k=30)
    ranks = {
        "keyword": [names[i] for i in dense.metadata_store.keyword_ids(query, None, 5)],
        "bm25": [names[i] for i, _ in engine.bm25_index.search_ids(query, top_k=5)],
        "dense": [h.filename for h in dense.search(query, top_k=5)],
        "hybrid": [h.filename for h in hybrid],
    }
    row = {"id": case["id"], "ranks": ranks}
    if llm and case["review"]:
        sources = [
            dict(
                doc_id=h.document_id,
                chunk_id=h.chunk_id,
                filename=h.filename,
                excerpt=h.text,
                page_number=1,
                category=h.category,
                similarity=round(h.score, 3),
            )
            for h in hybrid
        ]
        llm.local_llm.set_seed(42)
        answer, _, _ = llm.generate_answer(
            question=query, sources=sources, retrieval_profile="quality"
        )
        if llm.last_generation_stats.get("completion_tokens") is None:
            raise RuntimeError("Generation failed or returned a fallback")
        row["answer"] = answer
        row["citations"] = {c.source_id: c.filename for c in validate_citations(answer, sources)}
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--gguf", type=Path, help="Generate the prespecified citation sample")
    parser.add_argument("--output", type=Path, required=True, help="New file, never overwritten")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    for key in list(os.environ):
        if key.startswith("DOCMIND_"):
            del os.environ[key]
    os.environ.update(HF_HUB_OFFLINE="1", PYTHON_DOTENV_DISABLED="1", DOCMIND_LLM_THREADS="4")
    import torch
    from services.embedder import QwenEmbeddingService
    from services.llm import LLMService
    from services.vector_reuse import file_digest, model_key

    torch.set_num_threads(4)
    data = json.loads((ROOT / f"{args.split}.json").read_text(encoding="utf8"))
    model = QwenEmbeddingService()
    model.load_local_model(str(args.model.resolve()))
    if not model.is_ready:
        raise RuntimeError("Local embeddings required")
    llm = LLMService(model_path=str(args.gguf.resolve())) if args.gguf else None
    if llm and not llm.model_ready:
        raise RuntimeError("Local GGUF required")
    manifest = dict(
        experiment="search-v2",
        split=args.split,
        dataset=hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(),
        model=model_key(args.model),
        gguf=file_digest(args.gguf) if llm else None,
        versions={
            lib: version(lib)
            for lib in (
                "torch",
                "transformers",
                "sentence-transformers",
                "faiss-cpu",
                "llama-cpp-python",
                "python-docx",
                "python-pptx",
                "openpyxl",
            )
        },
    )
    with tempfile.TemporaryDirectory() as tmp:
        engine, names = build(Path(tmp), data["documents"], model)
        manifest["rows"] = [evaluate(engine, names, case, llm) for case in data["cases"]]
    with args.output.open("x", encoding="utf8") as out:
        json.dump(manifest, out, ensure_ascii=False, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
