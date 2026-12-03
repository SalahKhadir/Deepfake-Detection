import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.api.router import api_router
from app.core.config import Settings
from app.inference.detector import Detector

settings = Settings()
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    application.state.inference_lock = asyncio.Lock()
    try:
        application.state.detector = await run_in_threadpool(
            Detector, settings.models_dir, settings.inference_threads
        )
    except Exception as error:
        logger.warning("Detector unavailable at startup: %s", error)
    try:
        yield
    finally:
        application.state.detector = None


app = FastAPI(
    title=settings.name,
    version=settings.version,
    description="CPU inference API for the EMSI Rabat Deep Learning project.",
    debug=settings.debug,
    lifespan=lifespan,
)
app.state.settings = settings
app.state.detector = None
app.include_router(api_router)
