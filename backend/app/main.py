"""FLOODTRACE FastAPI application entrypoint."""

from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .database import init_db
from .routers.missions import router as missions_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.ensure_dirs()
    init_db()
    yield


settings = get_settings()
settings.ensure_dirs()

app = FastAPI(
    title="FLOODTRACE API",
    description="Multi-Agent AI Disaster Intelligence and Emergency Response Platform",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = list(
    dict.fromkeys(
        [
            "https://frontend-chi-fawn-20.vercel.app",
            *[o for o in settings.cors_origin_list if o != "*"],
        ]
    )
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

outputs_path = Path(settings.output_dir).resolve()
outputs_path.mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(outputs_path)), name="outputs")

app.include_router(missions_router)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "floodtrace-api"}


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled application error: %s", exc)
    detail = (
        "Internal server error."
        if settings.env == "production"
        else f"Internal server error: {str(exc)}"
    )
    return JSONResponse(status_code=500, content={"detail": detail})
