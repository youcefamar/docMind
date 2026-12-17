"""Permission-scoped passage search and access to managed originals."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from models.contracts import (
    ChunkRecord,
    DocumentRecord,
    Passage,
    Principal,
    SearchMode,
    SearchRequest,
    SearchResponse,
)
from routes.session import current_user
from services.runtime import dense_index, ingestion_service, quality_retriever
from services.settings import settings

router = APIRouter(prefix="/api", tags=["Search"])


def _document(doc_id: str, user: Principal) -> DocumentRecord:
    doc = ingestion_service.metadata_store.get_document(doc_id)
    if not doc or not user.permits(doc.category):
        raise HTTPException(404, "Document unavailable.")
    return doc


def _passage(doc: DocumentRecord, chunk: ChunkRecord) -> Passage:
    location = {".pptx": "slide", ".xlsx": "sheet", ".xls": "sheet"}.get(
        Path(doc.filename).suffix.lower(), chunk.location_type
    )
    return Passage(
        document_id=doc.id,
        filename=doc.filename,
        category=doc.category,
        chunk_id=chunk.id,
        chunk_index=chunk.chunk_index,
        chunk_count=doc.chunk_count,
        location_type=location,
        location_value=chunk.location_value,
        total_pages=doc.total_pages,
        excerpt=chunk.text,
    )


def selected_passage(chunk_id: str, user: Principal) -> Passage:
    chunk = ingestion_service.metadata_store.get_chunk(chunk_id)
    if not chunk:
        raise HTTPException(404, "Passage unavailable.")
    return _passage(_document(chunk.document_id, user), chunk)


@router.post("/search")
def search(request: SearchRequest, user: Principal = Depends(current_user)) -> SearchResponse:
    start = perf_counter()
    query = request.query.strip()
    if not query:
        raise HTTPException(400, "Enter a search query.")
    scope = None if user.admin else user.categories
    if request.category and request.category.casefold() != "all":
        if not user.permits(request.category):
            raise HTTPException(403, "Category unavailable.")
        scope = frozenset([request.category])

    if request.mode == SearchMode.KEYWORD:
        ids = ingestion_service.metadata_store.keyword_ids(query, scope, request.limit)
    else:
        if not dense_index or not dense_index.ready or not dense_index.model_ready:
            raise HTTPException(503, "Embeddings or index unavailable. Try keyword search.")
        if request.mode == SearchMode.SEMANTIC:
            hits = dense_index.search(query, category=scope, top_k=request.limit)
        else:
            if not quality_retriever or not quality_retriever.ready:
                raise HTTPException(503, "Hybrid index unavailable. Try keyword search.")
            hits = quality_retriever.search(
                query,
                category=scope,
                final_k=request.limit,
                candidate_k=max(settings.quality_candidate_k, request.limit),
            )
        ids = [hit.chunk_id for hit in hits]
    results = []
    for chunk_id in ids:
        passage = selected_passage(chunk_id, user)
        if scope is None or passage.category in scope:
            results.append(passage)
    return SearchResponse(
        mode=request.mode, results=results, elapsed_ms=round((perf_counter() - start) * 1000, 2)
    )


@router.get("/doc/{doc_id}/preview")
def preview(
    doc_id: str,
    index: int = Query(0, ge=0),
    page: int | None = Query(None, ge=1),
    user: Principal = Depends(current_user),
) -> Passage:
    doc = _document(doc_id, user)
    chunk = ingestion_service.metadata_store.preview_chunk(doc_id, index, page)
    if not chunk:
        raise HTTPException(404, "No extracted passage here.")
    return _passage(doc, chunk)


@router.get("/doc/{doc_id}/download", response_class=FileResponse)
def download(doc_id: str, user: Principal = Depends(current_user)):
    doc = _document(doc_id, user)
    root = ingestion_service.documents_root.resolve()
    path = Path(doc.original_path).resolve()
    if path.parent != root / doc.id or path.name != doc.filename or not path.is_file():
        raise HTTPException(404, "Original unavailable.")
    return FileResponse(
        path,
        filename=doc.filename,
        media_type="application/octet-stream",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
