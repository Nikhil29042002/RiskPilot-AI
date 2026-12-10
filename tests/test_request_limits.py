import asyncio

from fastapi.testclient import TestClient

from app.api import limits
from app.main import app


def test_large_declared_bodies_are_rejected_before_routing(monkeypatch):
    monkeypatch.setattr(limits, "JSON_BODY_BYTES", 10)
    with TestClient(app) as client:
        response = client.post("/api/v1/risk/analyze", content=b"{}",
                               headers={"Content-Length": "11"})
    assert response.status_code == 413


def test_streaming_limit_without_content_length(monkeypatch):
    monkeypatch.setattr(limits, "UPLOAD_BODY_BYTES", 10)
    chunks = iter([b"123456", b"78901"])
    with TestClient(app) as client:
        response = client.post(limits.PDF_UPLOAD_PATH, content=chunks)
    assert response.status_code == 413


def test_timeout_and_in_flight_limit(monkeypatch):
    monkeypatch.setattr(limits, "BODY_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(limits, "MAX_ACTIVE_REQUESTS", 1)

    async def verify():
        entered = asyncio.Event()
        statuses = {}

        async def endpoint(scope, receive, send):
            raise AssertionError("Rejected requests must not reach the endpoint")

        async def receive():
            entered.set()
            await asyncio.Event().wait()

        def record(label):
            async def send(message):
                if message["type"] == "http.response.start":
                    statuses[label] = message["status"]
            return send

        scope = {"type": "http", "path": "/test", "method": "POST", "headers": []}
        middleware = limits.RequestLimits(endpoint)
        first = asyncio.create_task(middleware(scope, receive, record("slow")))
        await entered.wait()
        await middleware(scope, receive, record("overloaded"))
        await first
        await middleware(scope, receive, record("after timeout"))
        assert statuses == {"slow": 408, "overloaded": 503, "after timeout": 408}

    asyncio.run(verify())
