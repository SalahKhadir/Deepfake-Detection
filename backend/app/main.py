from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import Settings

settings = Settings()

app = FastAPI(
    title=settings.name,
    version=settings.version,
    description=(
        "Backend for the EMSI Rabat Deep Learning project on detecting "
        "manipulated images and videos. This scaffold exposes API liveness "
        "and documentation."
    ),
    debug=settings.debug,
)
app.include_router(api_router)
