from fastapi import APIRouter, Depends
from models.contracts import Principal
from routes.session import current_user
from services.settings import settings

router = APIRouter(prefix="/api/config", tags=["Configuration"])


@router.get("/")
async def get_public_configuration(user: Principal = Depends(current_user)) -> dict:
    """Expose safe UI/runtime options without exposing secrets or file paths."""

    categories = [c for c in settings.categories if user.permits(c)]
    return {
        "categories": categories,
        "default_category": settings.default_category if user.admin else next(iter(categories), None),
        "category_filter_options": ["All", *categories],
        "supported_extensions": list(settings.supported_extensions),
        "max_file_size_mb": settings.max_file_size_mb,
        "retrieval_profiles": ["fast", "quality"],
        "retrieval_defaults": {
            "fast_top_k": settings.fast_top_k,
            "quality_final_k": settings.quality_final_k,
            "quality_candidate_k": settings.quality_candidate_k,
        },
        "suggested_prompts": list(settings.suggested_prompts),
    }
