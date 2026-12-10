"""COREVA AI API.

Все запросы к базе идут от имени пользователя (JWT и RLS), сервисный ключ не нужен.
Лимиты тарифа проверяются функцией consume_request в базе.
"""

import hashlib
import json
import os
import secrets
from datetime import datetime, timezone
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
MODEL_API_BASE_URL = os.getenv("MODEL_API_BASE_URL", "").rstrip("/")
MODEL_API_KEY = os.getenv("MODEL_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "")
CORS_ORIGINS = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()
]
MAX_CHARS = 8000
REQUEST_TOKEN_BUDGET = 4000  # заявленный бюджет токенов на запрос, сверяется с тарифом

app = FastAPI(title="COREVA AI API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_CHARS)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=300)


class KeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


def supa_headers(token: str) -> dict:
    return {
        "apikey": SUPABASE_ANON_KEY,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def require_config():
    if not (SUPABASE_URL and SUPABASE_ANON_KEY):
        raise HTTPException(status_code=503, detail="Авторизация не настроена на сервере")


async def current_user(authorization: str | None) -> tuple[str, str]:
    """Возвращает (user_id, token), если JWT валиден."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Нужна авторизация")
    require_config()
    token = authorization.removeprefix("Bearer ")
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"{SUPABASE_URL}/auth/v1/user", headers=supa_headers(token))
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="Сессия недействительна, войдите заново")
    return r.json()["id"], token


async def supa_get(token: str, path: str):
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"{SUPABASE_URL}/rest/v1/{path}", headers=supa_headers(token))
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Ошибка базы данных")
    return r.json()


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    return {
        "auth_configured": bool(SUPABASE_URL and SUPABASE_ANON_KEY),
        "model_configured": bool(MODEL_API_BASE_URL and MODEL_API_KEY and MODEL_NAME),
    }


@app.get("/v1/models")
async def list_models(authorization: str | None = Header(default=None)):
    await current_user(authorization)
    if not (MODEL_API_BASE_URL and MODEL_API_KEY and MODEL_NAME):
        return {"data": []}
    return {"data": [{"id": MODEL_NAME, "object": "model"}]}


@app.get("/v1/subscription")
async def subscription(authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    profile = (await supa_get(token, f"profiles?select=plan,role&id=eq.{uid}"))
    if not profile:
        raise HTTPException(status_code=404, detail="Профиль не найден")
    plan_id = profile[0]["plan"]
    plan = (await supa_get(token, f"plans?select=*&id=eq.{plan_id}"))[0]
    return {"plan": plan, "role": profile[0]["role"]}


@app.get("/v1/usage")
async def usage(authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    period = datetime.now(timezone.utc).date().replace(day=1).isoformat()
    rows = await supa_get(token, f"usage_records?select=requests,tokens&user_id=eq.{uid}&period=eq.{period}")
    row = rows[0] if rows else {"requests": 0, "tokens": 0}
    return {"period": period, **row}


@app.get("/v1/keys")
async def list_keys(authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    return {"data": await supa_get(token, "api_keys?select=id,name,key_prefix,created_at,revoked_at&order=created_at.desc")}


@app.post("/v1/keys", status_code=201)
async def create_key(body: KeyCreate, authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    raw = "cv_" + secrets.token_urlsafe(32)
    record = {
        "user_id": uid,
        "name": body.name,
        "key_prefix": raw[:10],
        "key_hash": hashlib.sha256(raw.encode()).hexdigest(),
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(
            f"{SUPABASE_URL}/rest/v1/api_keys",
            headers={**supa_headers(token), "Prefer": "return=representation"},
            json=record,
        )
    if r.status_code not in (200, 201):
        raise HTTPException(status_code=502, detail="Не удалось сохранить ключ")
    saved = r.json()[0]
    # Сырой ключ показывается только один раз и не хранится.
    return {"id": saved["id"], "name": saved["name"], "key": raw, "key_prefix": saved["key_prefix"]}


@app.delete("/v1/keys/{key_id}")
async def revoke_key(key_id: str, authorization: str | None = Header(default=None)):
    _, token = await current_user(authorization)
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.patch(
            f"{SUPABASE_URL}/rest/v1/api_keys?id=eq.{key_id}",
            headers={**supa_headers(token), "Prefer": "return=representation"},
            json={"revoked_at": datetime.now(timezone.utc).isoformat()},
        )
    if r.status_code not in (200, 204) or (r.status_code == 200 and not r.json()):
        raise HTTPException(status_code=404, detail="Ключ не найден")
    return {"revoked": True}


async def consume(token: str, requested_tokens: int) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(
            f"{SUPABASE_URL}/rest/v1/rpc/consume_request",
            headers=supa_headers(token),
            json={"p_requested_tokens": requested_tokens},
        )
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Ошибка проверки лимитов")
    return r.json()


@app.post("/v1/chat/completions")
async def chat_completions(req: ChatRequest, authorization: str | None = Header(default=None)):
    _, token = await current_user(authorization)

    if not (MODEL_API_BASE_URL and MODEL_API_KEY and MODEL_NAME):
        raise HTTPException(status_code=503, detail="Модель ещё не подключена")

    verdict = await consume(token, REQUEST_TOKEN_BUDGET)
    if not verdict.get("allowed"):
        reason = verdict.get("reason")
        detail = "Исчерпан месячный лимит запросов тарифа" if reason == "monthly_limit" else "Запрос превышает лимит токенов тарифа"
        raise HTTPException(status_code=429, detail=detail)

    # Обрезаем контекст по лимиту тарифа (системных сообщений здесь нет).
    limit = int(verdict.get("max_context_messages", 20))
    messages = [m.model_dump() for m in req.messages][-limit:]

    payload = {"model": MODEL_NAME, "messages": messages, "stream": True}
    headers = {"Authorization": f"Bearer {MODEL_API_KEY}", "Content-Type": "application/json"}

    client = httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=120.0))
    try:
        request = client.build_request("POST", f"{MODEL_API_BASE_URL}/chat/completions", json=payload, headers=headers)
        upstream = await client.send(request, stream=True)
    except httpx.HTTPError:
        await client.aclose()
        raise HTTPException(status_code=502, detail="Модель временно недоступна")

    if upstream.status_code != 200:
        await upstream.aclose()
        await client.aclose()
        raise HTTPException(status_code=502, detail="Модель вернула ошибку")

    async def generate():
        try:
            async for line in upstream.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    delta = json.loads(data)["choices"][0]["delta"].get("content")
                except (ValueError, KeyError, IndexError, AttributeError):
                    continue
                if delta:
                    yield delta
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(generate(), media_type="text/plain; charset=utf-8")
