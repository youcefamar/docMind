import logging
import os

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from services.logging_filters import configure_uvicorn_access_logs

# Load environment variables
load_dotenv()
logging.basicConfig(
    level=os.getenv("DOCMIND_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
configure_uvicorn_access_logs()

from routes import session  # noqa: E402
from routes.chat import router as chat_router  # noqa: E402
from routes.config import router as config_router  # noqa: E402
from routes.documents import router as docs_router  # noqa: E402
from routes.models import router as models_router  # noqa: E402
from routes.search import router as search_router  # noqa: E402
from routes.sources import router as sources_router  # noqa: E402
from routes.status import router as status_router  # noqa: E402
from services.settings import settings  # noqa: E402

app = FastAPI(
    title="DocMind API",
    description="Offline Internal Knowledge Assistant API with local Qwen generation",
    version="1.0.0"
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    if request.url.path == "/api/session":
        return JSONResponse(status_code=422, content={"detail": "Invalid login fields."})
    return await request_validation_exception_handler(request, error)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, error: Exception):
    """Keep API failures machine-readable while retaining the traceback locally."""
    logging.getLogger("docmind.api").exception(
        "[API] unhandled error method=%s path=%s",
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error. Check the backend terminal logs.",
            "code": "internal_server_error",
        },
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(session.router)
for router in (chat_router, search_router, config_router, docs_router, status_router):
    app.include_router(router, dependencies=[Depends(session.current_user)])
for router in (models_router, sources_router):
    app.include_router(router, dependencies=[Depends(session.administrator)])


@app.get("/", tags=["Health"])
async def root():
    return {
        "app": "DocMind Backend API",
        "status": "online",
        "version": "1.0.0",
        "docs_url": "/docs"
    }

@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
