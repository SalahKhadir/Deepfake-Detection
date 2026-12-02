from fastapi import APIRouter

from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", summary="Check application liveness")
async def get_health() -> HealthResponse:
    """Return the API's liveness status."""
    return HealthResponse(status="ok", service="deepfake-detection-api")
