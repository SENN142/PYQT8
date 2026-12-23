import json

import pytest
from fastapi.testclient import TestClient
from loguru import logger

from app.config import settings
from app.logging_config import setup_logging
from app.main import app


VALID_USER = {"username": "alice", "age": 25, "email": "alice@example.com", "password": "Securepass1!"}


@pytest.fixture
def client_and_log(tmp_path, monkeypatch):
    path = tmp_path / "test.log"
    monkeypatch.setattr(settings, "log_file", str(path))
    monkeypatch.setattr(settings, "log_level", "INFO")
    setup_logging()
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, path
    logger.complete()
    logger.remove()


def read_records(path):
    logger.complete()
    return [json.loads(line)["record"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.mark.parametrize("uri,status,error_type", [
    ("/test/a/-5", 409, "CustomAError"),
    ("/test/b/200", 404, "CustomBError"),
    ("/test/http", 403, "HTTPException"),
    ("/missing-route", 404, "HTTPException"),
    ("/test/boom", 500, "InternalServerError"),
])
def test_error_responses(client_and_log, uri, status, error_type):
    client, _ = client_and_log
    response = client.get(uri, headers={"X-Request-ID": "lab8-test-id"})
    assert response.status_code == status
    assert response.json()["status_code"] == status
    assert response.json()["error_type"] == error_type
    assert response.headers["X-Request-ID"] == "lab8-test-id"


def test_valid_registration(client_and_log):
    client, _ = client_and_log
    response = client.post("/users/register", json=VALID_USER)
    assert response.status_code == 200
    assert response.json() == {"username": "alice", "email": "alice@example.com"}


def test_validation_error(client_and_log):
    client, _ = client_and_log
    response = client.post("/users/register", json={"username": "a", "age": 17, "email": "not-email", "password": "short"})
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    data = response.json()
    assert data["status"] == 422
    assert {e["field"] for e in data["errors"]} == {"body.username", "body.age", "body.email", "body.password"}


@pytest.mark.parametrize("password", ["Securepwd!", "Securepwd1"])
def test_password_complexity(client_and_log, password):
    client, _ = client_and_log
    response = client.post("/users/register", json={**VALID_USER, "password": password})
    assert response.status_code == 422
    assert any(e["field"] == "body.password" for e in response.json()["errors"])


def test_request_id_generated_and_propagated(client_and_log):
    client, path = client_and_log
    response = client.get("/test/a/-5")
    request_id = response.headers["X-Request-ID"]
    assert request_id and request_id != client.get("/").headers["X-Request-ID"]
    assert any(r["extra"].get("request_id") == request_id for r in read_records(path))


def test_log_written_and_sensitive_fields_masked(client_and_log):
    client, path = client_and_log
    payload = {"password": "private-password-123", "nested": [{"token": "private-token-456"}], "data": "test"}
    response = client.post("/test/echo", json=payload, headers={"Authorization": "Bearer private-header-789", "X-Request-ID": "echo-id"})
    assert response.status_code == 200
    records = read_records(path)
    echo = next(r for r in records if r["message"] == "Echo request")
    extra = echo["extra"]
    assert extra["request_id"] == "echo-id"
    assert extra["headers"]["authorization"] == "***"
    assert json.loads(extra["body"]) == {"password": "***", "nested": [{"token": "***"}], "data": "test"}
    raw = path.read_text(encoding="utf-8")
    for sensitive in ("private-password-123", "private-token-456", "private-header-789"):
        assert sensitive not in raw
