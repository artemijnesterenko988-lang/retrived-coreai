"""COREVA AI API: проверка сессии Supabase и потоковый чат через OpenAI-совместимую модель.

Модель подключается переменными окружения. Если они не заданы, чат возвращает 503 и не имитирует ответы.
"""

import json
import os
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
MAX_MESSAGES = 50
MAX_CHARS = 8000

app = FastAPI(title="COREVA AI API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_CHARS)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=MAX_MESSAGES)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    return {
        "auth_configured": bool(SUPABASE_URL and SUPABASE_ANON_KEY),
        "model_configured": bool(MODEL_API_BASE_URL and MODEL_API_KEY and MODEL_NAME),
    }


async def verify_user(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Нужна авторизация")
    if not (SUPABASE_URL and SUPABASE_ANON_KEY):
        raise HTTPException(status_code=503, detail="Авторизация не настроена на сервере")
    token = authorization.removeprefix("Bearer ")
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(
            f"{SUPABASE_URL}/auth/v1/user",
            headers={"apikey": SUPABASE_ANON_KEY, "Authorization": f"Bearer {token}"},
        )
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="Сессия недействительна, войдите заново")
    return r.json()["id"]


@app.post("/v1/chat/completions")
async def chat_completions(req: ChatRequest, authorization: str | None = Header(default=None)):
    await verify_user(authorization)

    if not (MODEL_API_BASE_URL and MODEL_API_KEY and MODEL_NAME):
        raise HTTPException(status_code=503, detail="Модель ещё не подключена")

    payload = {
        "model": MODEL_NAME,
        "messages": [m.model_dump() for m in req.messages],
        "stream": True,
    }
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
