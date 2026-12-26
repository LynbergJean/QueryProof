from fastapi.testclient import TestClient

from queryproof.api.main import create_app


def test_health():
    response = TestClient(create_app()).get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})
