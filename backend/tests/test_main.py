import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app import main


client = TestClient(main.app)


def test_chat_requires_bearer_token():
    response = client.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "hi"}]})
    assert response.status_code == 401


def test_chat_validates_message_role_and_content():
    response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer invalid"},
                           json={"messages": [{"role": "system", "content": "hi"}]})
    assert response.status_code == 422


def test_key_generation_and_hashing():
    raw = main.generate_api_key()
    assert raw.startswith("cv_")
    assert len(raw) > 40
    assert main.hash_api_key(raw) == hashlib.sha256(raw.encode()).hexdigest()
    assert main.hash_api_key(raw) != raw


@pytest.mark.asyncio
async def test_api_key_auth_uses_hash_and_rejects_revoked(monkeypatch):
    monkeypatch.setattr(main, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(main, "SUPABASE_ANON_KEY", "anon")
    monkeypatch.setattr(main, "SUPABASE_SERVICE_ROLE_KEY", "service-secret")

    class Response:
        status_code = 200
        def json(self):
            return []

    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, url, headers):
            assert "key_hash=eq." + main.hash_api_key("cv_example") in url
            assert "revoked_at=is.null" in url
            return Response()

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    with pytest.raises(main.HTTPException) as exc:
        await main.authenticate("Bearer cv_example")
    assert exc.value.status_code == 401



@pytest.mark.asyncio
async def test_api_key_auth_accepts_active_key(monkeypatch):
    monkeypatch.setattr(main, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(main, "SUPABASE_ANON_KEY", "anon")
    monkeypatch.setattr(main, "SUPABASE_SERVICE_ROLE_KEY", "service-secret")

    class Response:
        status_code = 200
        def json(self):
            return [{"user_id": "00000000-0000-0000-0000-000000000001"}]

    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, url, headers):
            assert headers["Authorization"] == "Bearer service-secret"
            assert "key_hash=eq." + main.hash_api_key("cv_example") in url
            return Response()

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    auth = await main.authenticate("Bearer cv_example")
    assert auth.user_id == "00000000-0000-0000-0000-000000000001"
    assert auth.api_key is True
    assert auth.credential == main.hash_api_key("cv_example")


@pytest.mark.asyncio
async def test_chat_returns_429_when_quota_exhausted(monkeypatch):
    async def fake_auth(_auth): return _auth_context()
    monkeypatch.setattr(main, "authenticate", fake_auth)
    monkeypatch.setattr(main, "MODEL_API_BASE_URL", "https://model.example/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "test-key")
    monkeypatch.setattr(main, "MODEL_NAME", "test-model")
    async def denied(*args): return {"allowed": False, "reason": "rate_limit"}
    monkeypatch.setattr(main, "consume", denied)
    response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer jwt"},
                           json={"messages": [{"role": "user", "content": "hello"}]})
    assert response.status_code == 429


def _auth_context():
    return main.AuthContext(user_id="00000000-0000-0000-0000-000000000001", credential="jwt", api_key=False)


@pytest.mark.asyncio
async def test_context_is_trimmed_to_plan_limit(monkeypatch):
    async def fake_auth(_auth): return _auth_context()
    monkeypatch.setattr(main, "authenticate", fake_auth)
    monkeypatch.setattr(main, "MODEL_API_BASE_URL", "https://model.example/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "test-key")
    monkeypatch.setattr(main, "MODEL_NAME", "test-model")
    monkeypatch.setattr(main, "consume", lambda *args: _allowed())
    captured = {}

    class Upstream:
        status_code = 200
        async def aclose(self): pass
        async def aiter_lines(self):
            yield "data: [DONE]"

    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        def build_request(self, method, url, json, headers):
            captured.update(json)
            return object()
        async def send(self, request, stream=True): return Upstream()
        async def aclose(self): pass

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    messages = [{"role": "user", "content": str(i)} for i in range(5)]
    response = await main.chat_completions(main.ChatRequest(messages=messages), "Bearer jwt")
    async for _ in response.body_iterator:
        pass
    assert [m["content"] for m in captured["messages"]] == ["3", "4"]


async def _allowed():
    return {"allowed": True, "max_context_messages": 2}
