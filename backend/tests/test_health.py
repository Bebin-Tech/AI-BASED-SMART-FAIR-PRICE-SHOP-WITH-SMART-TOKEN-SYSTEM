from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_readiness_executes_query():
    with TestClient(create_app(Settings("sqlite://", ()))) as client:
        response = client.get("/api/v1/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "database": "connected"}


def test_database_failure_leaves_liveness_available(tmp_path):
    url = f"sqlite:///{tmp_path.as_posix()}/missing/db.sqlite"
    with TestClient(create_app(Settings(url, ()))) as client:
        assert client.get("/api/v1/health/live").status_code == 200
        response = client.get("/api/v1/health/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable", "database": "unavailable"}


def test_cors_allows_only_configured_origin():
    allowed = "http://localhost:5173"
    with TestClient(create_app(Settings("sqlite://", (allowed,)))) as client:
        endpoint = "/api/v1/health/live"
        assert client.get(endpoint, headers={"Origin": allowed}).headers["access-control-allow-origin"] == allowed
        assert "access-control-allow-origin" not in client.get(
            endpoint, headers={"Origin": "https://other.example"}
        ).headers
