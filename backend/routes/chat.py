import logging
import os
import time
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from models.contracts import Principal, RetrievalProfile
from pydantic import BaseModel, Field
from routes.search import selected_passage
from routes.session import current_user
from services.llm import citation_is_supported, validate_citations
from services.runtime import dense_index, llm_service, quality_retriever
from services.scope import CategoryScope
from services.settings import settings

router = APIRouter(prefix="/api", tags=["Chat"])
logger = logging.getLogger("docmind.chat")


class ChatMessage(BaseModel):
    sender: str
    content: str


class AskRequest(BaseModel):
    evidence_chunk_id: str | None = Field(None, min_length=1, max_length=512)
    question: str = Field(..., min_length=1, json_schema_extra={"example": "What is the remote work policy?"})
    category: Optional[str] = Field("All", description="Configured category filter or All")
    chat_history: Optional[List[Dict[str, str]]] = Field(
        default=[], description="Multi-turn conversation history"
    )
    retrieval_profile: RetrievalProfile = RetrievalProfile.FAST


class SourceResponse(BaseModel):
    doc_id: str
    chunk_id: Optional[str] = None
    filename: str
    category: str
    page_number: int
    total_pages: int
    excerpt: str
    similarity: float | None
    rank: Optional[int] = None
    location_type: str = "page"
    location_value: str = "1"


class AskResponse(BaseModel):
    answer: str
    confidence_score: float
    confidence_label: str
    sources: List[SourceResponse]
    citations: List[Dict[str, object]] = Field(default_factory=list)
    retrieval_profile: RetrievalProfile


def _dense_sources(question: str, category: CategoryScope, top_k: int) -> list[dict]:
    if not dense_index or not dense_index.model_ready:
        return []
    results = dense_index.search(question, category=category, top_k=top_k)
    sources = []
    for result in results:
        document = dense_index.metadata_store.get_document(result.document_id)
        if not document:
            continue
        page_number = int(result.location_value) if result.location_type == "page" else 1
        sources.append(
            {
                "doc_id": result.document_id,
                "chunk_id": result.chunk_id,
                "filename": result.filename,
                "category": result.category,
                "page_number": page_number,
                "total_pages": document.total_pages,
                "excerpt": result.text,
                "similarity": round(result.score, 3),
                "rank": result.rank,
                "location_type": result.location_type,
                "location_value": result.location_value,
            }
        )
    return sources


@router.post("/ask", response_model=AskResponse)
async def ask_question(request: AskRequest, user: Principal = Depends(current_user)):
    scope: CategoryScope = request.category
    if not user.admin:
        if not scope or scope.casefold() == "all":
            scope = user.categories
        elif not user.permits(scope):
            raise HTTPException(403, "Category unavailable.")
        else:
            scope = frozenset([scope])
    started_at = time.perf_counter()
    log_question = os.getenv("DOCMIND_LOG_QUERIES", "false").lower() == "true"
    question_marker = request.question if log_question else "<hidden>"
    logger.info(
        "[ASK] received profile=%s category=%s question=%s",
        request.retrieval_profile.value,
        request.category,
        question_marker,
    )
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    evidence = None
    if request.evidence_chunk_id:
        evidence = selected_passage(request.evidence_chunk_id, user)
        if not llm_service.model_ready:
            raise HTTPException(503, "Local generation unavailable. The passage is still readable.")
        if request.category and request.category.casefold() not in {"all", evidence.category.casefold()}:
            raise HTTPException(403, "Category unavailable.")
    if evidence is None and request.retrieval_profile is RetrievalProfile.QUALITY and (
        quality_retriever is None or not quality_retriever.ready
    ):
        raise HTTPException(
            status_code=501,
            detail="Quality retrieval requires a ready Qwen dense index and BM25 index.",
        )

    try:
        retrieval_started_at = time.perf_counter()
        if evidence:
            sources = [{
                "doc_id": evidence.document_id, "chunk_id": evidence.chunk_id,
                "filename": evidence.filename, "category": evidence.category,
                "page_number": int(evidence.location_value) if evidence.location_value.isdigit() else 1,
                "total_pages": evidence.total_pages, "excerpt": evidence.excerpt,
                "location_type": evidence.location_type, "location_value": evidence.location_value,
                "rank": 1, "similarity": None,
            }]
        elif request.retrieval_profile is RetrievalProfile.QUALITY:
            quality_results = quality_retriever.search(
                request.question,
                category=scope,
                final_k=settings.quality_final_k,
                candidate_k=settings.quality_candidate_k,
            )
            sources = []
            for result in quality_results:
                document = quality_retriever.dense_index.metadata_store.get_document(
                    result.document_id
                )
                if not document:
                    continue
                sources.append(
                    {
                        "doc_id": result.document_id,
                        "chunk_id": result.chunk_id,
                        "filename": result.filename,
                        "category": result.category,
                        "page_number": int(result.location_value)
                        if result.location_type == "page"
                        else 1,
                        "total_pages": document.total_pages,
                        "excerpt": result.text,
                        "similarity": round(result.score, 3),
                        "rank": result.rank,
                        "location_type": result.location_type,
                        "location_value": result.location_value,
                    }
                )
        else:
            sources = _dense_sources(
                request.question,
                scope,
                top_k=settings.fast_top_k,
            )
        if not user.admin:
            sources = [source for source in sources if user.permits(source["category"])]
        retrieval_ms = (time.perf_counter() - retrieval_started_at) * 1000
        logger.info(
            "[ASK] retrieval profile=%s sources=%d elapsed_ms=%.1f dense_ready=%s",
            request.retrieval_profile.value,
            len(sources),
            retrieval_ms,
            bool(dense_index and dense_index.model_ready),
        )
        for source in sources:
            logger.info(
                "[ASK] source rank=%s file=%s location=%s:%s score=%s",
                source.get("rank"),
                source.get("filename"),
                source.get("location_type", "page"),
                source.get("location_value", source.get("page_number", "1")),
                source.get("similarity"),
            )

        generation_started_at = time.perf_counter()
        answer, confidence_score, confidence_label = llm_service.generate_answer(
            question=request.question,
            sources=sources,
            chat_history=[] if evidence else request.chat_history,
            retrieval_profile="selected" if evidence else request.retrieval_profile.value,
        )
        generation_ms = (time.perf_counter() - generation_started_at) * 1000
        citations = [
            {
                "source_id": citation.source_id,
                "chunk_id": citation.chunk_id,
                "doc_id": citation.document_id,
                "filename": citation.filename,
                "location_type": citation.location_type,
                "location_value": citation.location_value,
                "excerpt": citation.excerpt,
                "supported": citation_is_supported(answer, citation),
            }
            for citation in validate_citations(answer, sources)
        ]
        total_ms = (time.perf_counter() - started_at) * 1000
        logger.info(
            "[ASK] completed sources=%d citations=%d confidence=%s llm_backend=%s "
            "llm_ready=%s retrieval_ms=%.1f generation_ms=%.1f total_ms=%.1f",
            len(sources),
            len(citations),
            confidence_label,
            getattr(llm_service, "backend", "unknown"),
            getattr(llm_service, "model_ready", False),
            retrieval_ms,
            generation_ms,
            total_ms,
        )

        return AskResponse(
            answer=answer,
            confidence_score=confidence_score,
            confidence_label=confidence_label,
            sources=[SourceResponse(**source) for source in sources],
            citations=citations,
            retrieval_profile=request.retrieval_profile,
        )
    except Exception as error:
        logger.exception("[ASK] failed after %.1f ms: %s", (time.perf_counter() - started_at) * 1000, error)
        raise HTTPException(status_code=500, detail="Could not process the question.") from error
