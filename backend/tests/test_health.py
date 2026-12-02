import asyncio
from http import HTTPStatus

import httpx
import pytest

from app.main import app


def get(path: str) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            return await client.get(path)

    return asyncio.run(request())


def test_health_returns_liveness() -> None:
    response = get("/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok", "service": "deepfake-detection-api"}


def test_openapi_documents_the_health_response_schema() -> None:
    response = get("/openapi.json")
    assert response.status_code == HTTPStatus.OK

    spec = response.json()
    response_schema = spec["paths"]["/health"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert response_schema["$ref"] == "#/components/schemas/HealthResponse"

    schema = spec["components"]["schemas"]["HealthResponse"]
    assert set(schema["required"]) == {"status", "service"}
    assert schema["properties"]["status"]["const"] == "ok"
    assert schema["properties"]["service"]["const"] == "deepfake-detection-api"


@pytest.mark.parametrize(
    ("path", "title"),
    [("/docs", "Swagger UI"), ("/redoc", "ReDoc")],
)
def test_documentation_is_available(path: str, title: str) -> None:
    response = get(path)

    assert response.status_code == HTTPStatus.OK
    assert "text/html" in response.headers["content-type"]
    assert title in response.text


def test_unknown_route_returns_not_found() -> None:
    response = get("/unknown-route")

    assert response.status_code == HTTPStatus.NOT_FOUND
