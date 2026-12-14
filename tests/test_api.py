import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://reader:pass@localhost/kmplot")

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def client() -> TestClient:
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot"))
    return TestClient(app)


def test_live_health_needs_no_database() -> None:
    with client() as test_client:
        response = test_client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_database_connection_failures_as_503() -> None:
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@127.0.0.1:1/kmplot"))
    with TestClient(app) as test_client:
        response = test_client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["code"] == "database_unavailable"


def test_invalid_probe_option_uses_consistent_error_contract() -> None:
    with client() as test_client:
        response = test_client.get("/api/v1/probequality/L1CAM?probe_set_option=invalid")
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert "requestId" in response.json()
    assert response.json()["requestId"] == response.headers["X-Request-ID"]


def test_openapi_exposes_probe_set_option() -> None:
    with client() as test_client:
        schema = test_client.get("/openapi.json").json()
    parameters = schema["paths"]["/api/v1/probequality/{term}"]["get"]["parameters"]
    option = next(parameter for parameter in parameters if parameter["name"] == "probe_set_option")
    assert option["required"] is True
