import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.api.router import api_router
from app.core.config import Settings
from app.inference.routing import load_detector

settings = Settings()
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    application.state.inference_lock = asyncio.Lock()
    config = application.state.settings
    selected = {"image": config.image_model, "video": config.video_model}
    loaded = {}
    for name in dict.fromkeys(selected.values()):
        try:
            loaded[name] = await run_in_threadpool(load_detector, name, config)
        except Exception as error:
            logger.warning("Detector %s unavailable at startup: %s", name, error)
    application.state.detectors = {
        media: loaded.get(name) for media, name in selected.items()
    }
    try:
        yield
    finally:
        application.state.detectors = {}


app = FastAPI(
    title=settings.name,
    version=settings.version,
    description="CPU inference API for the EMSI Rabat Deep Learning project.",
    debug=settings.debug,
    lifespan=lifespan,
)
app.state.settings = settings
app.state.detectors = {}
app.include_router(api_router)
