from fastapi import APIRouter, Depends
from models.contracts import Principal
from routes.session import current_user
from services.runtime import (
    bm25_index,
    dense_index,
    embedding_service,
    indexing_queue,
    llm_service,
    metadata_store,
    quality_retriever,
    reranker,
)

router = APIRouter(prefix="/api/runtime", tags=["Runtime"])


@router.get("/status")
async def runtime_status(user: Principal = Depends(current_user)) -> dict:
    """Expose safe readiness state for the workspace UI and local diagnostics."""

    documents = [doc for doc in metadata_store.list_documents() if user.permits(doc.category)]
    return {
        "embedding_ready": embedding_service.is_ready,
        "dense_index_ready": bool(dense_index and dense_index.ready),
        "bm25_index_ready": bm25_index.ready,
        "reranker_ready": reranker.is_ready,
        "quality_ready": bool(quality_retriever and quality_retriever.ready),
        "llm_ready": llm_service.model_ready,
        "llm_backend": llm_service.backend,
        "llm_model": llm_service.model_name,
        "document_count": len(documents),
        "indexed_document_count": sum(document.status.value == "indexed" for document in documents),
        "indexing_queue": indexing_queue.status() if user.admin else {},
    }
