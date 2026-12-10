"""COREVA AI API."""
import base64
import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal
from pathlib import Path
from urllib.parse import quote

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import FastAPI, Header, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
MODEL_API_BASE_URL = os.getenv("MODEL_API_BASE_URL", "").rstrip("/")
MODEL_API_KEY = os.getenv("MODEL_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "")
PROVIDER_ENCRYPTION_KEY = os.getenv("PROVIDER_ENCRYPTION_KEY", "")
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
MAX_CHARS = 8000
REQUEST_TOKEN_BUDGET = int(os.getenv("REQUEST_TOKEN_BUDGET", "4000"))

app = FastAPI(title="COREVA AI API", version="0.3.0")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"])


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_CHARS)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=300)
    provider_id: str | None = None
    model: str | None = Field(default=None, max_length=120)


class ProviderCreate(BaseModel):
    provider: Literal["openai", "anthropic", "deepseek", "qwen", "openrouter", "google", "groq", "cerebras", "mistral", "custom"]
    label: str = Field(min_length=1, max_length=80)
    api_key: str = Field(min_length=8, max_length=500)
    base_url: str | None = Field(default=None, max_length=300)
    model: str = Field(min_length=1, max_length=120)


class KeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class GeneratedFile(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=2_000_000)
    mime_type: str = Field(default="text/plain; charset=utf-8", max_length=120)


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    credential: str
    api_key: bool = False


def supa_headers(token: str) -> dict:
    return {"apikey": SUPABASE_ANON_KEY, "Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def service_headers() -> dict:
    if not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(status_code=503, detail="API-ключи временно недоступны на сервере")
    return {"apikey": SUPABASE_SERVICE_ROLE_KEY, "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json"}


def require_config():
    if not (SUPABASE_URL and SUPABASE_ANON_KEY):
        raise HTTPException(status_code=503, detail="Авторизация не настроена на сервере")


def generate_api_key() -> str:
    return "cv_" + secrets.token_urlsafe(32)


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

PROVIDER_DEFAULTS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "qwen": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": "https://api.groq.com/openai/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "custom": "",
}


def encryption_box() -> AESGCM:
    if not PROVIDER_ENCRYPTION_KEY:
        raise HTTPException(status_code=503, detail="Шифрование API-ключей не настроено на сервере")
    try:
        raw = base64.urlsafe_b64decode(PROVIDER_ENCRYPTION_KEY.encode("ascii"))
        if len(raw) != 32:
            raise ValueError("invalid key length")
        return AESGCM(raw)
    except Exception:
        raise HTTPException(status_code=503, detail="Некорректная конфигурация шифрования API-ключей")


def encrypt_provider_key(value: str) -> str:
    nonce = secrets.token_bytes(12)
    encrypted = encryption_box().encrypt(nonce, value.encode("utf-8"), b"coreva-provider-key-v1")
    return base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")


def decrypt_provider_key(value: str) -> str:
    try:
        raw = base64.urlsafe_b64decode(value.encode("ascii"))
        return encryption_box().decrypt(raw[:12], raw[12:], b"coreva-provider-key-v1").decode("utf-8")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="Не удалось расшифровать API-ключ провайдера")


def provider_headers(provider: str, api_key: str) -> dict:
    if provider == "anthropic":
        return {"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://coreva-ai-web.onrender.com"
        headers["X-Title"] = "COREVA AI"
    return headers


async def owned_provider(token: str, user_id: str, provider_id: str) -> dict:
    rows = await supa_get(token, f"user_provider_keys?select=id,provider,label,base_url,model,secret_ciphertext&id=eq.{quote(provider_id, safe='')}&user_id=eq.{quote(user_id, safe='')}&limit=1")
    if not rows:
        raise HTTPException(status_code=404, detail="Подключение провайдера не найдено")
    return rows[0]


@app.get("/v1/providers")
async def list_providers(authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    rows = await supa_get(token, f"user_provider_keys?select=id,provider,label,base_url,model,created_at&user_id=eq.{quote(uid, safe='')}&order=created_at.desc")
    return {"data": rows}


@app.post("/v1/providers", status_code=201)
async def create_provider(body: ProviderCreate, authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    base_url = (body.base_url or PROVIDER_DEFAULTS[body.provider]).strip().rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(status_code=400, detail="Адрес API должен начинаться с https://")
    if body.provider == "custom" and not body.base_url:
        raise HTTPException(status_code=400, detail="Для собственного провайдера укажи Base URL")
    record = {"user_id": uid, "provider": body.provider, "label": body.label.strip(),
              "base_url": base_url, "model": body.model.strip(),
              "secret_ciphertext": encrypt_provider_key(body.api_key.strip())}
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(f"{SUPABASE_URL}/rest/v1/user_provider_keys",
            headers={**supa_headers(token), "Prefer": "return=representation"}, json=record)
    if r.status_code not in (200, 201) or not r.json():
        raise HTTPException(status_code=502, detail="Не удалось сохранить подключение. Проверь доступ к профилю.")
    saved = r.json()[0]
    return {"id": saved["id"], "provider": saved["provider"], "label": saved["label"],
            "base_url": saved["base_url"], "model": saved["model"], "created_at": saved["created_at"]}


@app.delete("/v1/providers/{provider_id}")
async def delete_provider(provider_id: str, authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.delete(f"{SUPABASE_URL}/rest/v1/user_provider_keys?id=eq.{quote(provider_id, safe='')}&user_id=eq.{quote(uid, safe='')}",
            headers={**supa_headers(token), "Prefer": "return=representation"})
    if r.status_code not in (200, 204) or (r.status_code == 200 and not r.json()):
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    return {"deleted": True}


@app.post("/v1/providers/{provider_id}/test")
async def test_provider(provider_id: str, authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    row = await owned_provider(token, uid, provider_id)
    api_key = decrypt_provider_key(row["secret_ciphertext"])
    headers = provider_headers(row["provider"], api_key)
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(f"{row['base_url']}/models", headers=headers)
    if response.status_code == 200:
        data = response.json()
        models = data.get("data", data.get("models", [])) if isinstance(data, dict) else []
        return {"ok": True, "models": [{"id": m.get("id") or m.get("name")} for m in models if isinstance(m, dict) and (m.get("id") or m.get("name"))][:100]}
    if response.status_code in (401, 403):
        raise HTTPException(status_code=400, detail="Провайдер отклонил API-ключ. Проверь ключ и права доступа.")
    if response.status_code == 404:
        return {"ok": True, "models": [], "note": "Список моделей через /models недоступен. Попробуй отправить тестовое сообщение."}
    raise HTTPException(status_code=502, detail=f"Провайдер ответил HTTP {response.status_code}. Проверь адрес API.")


async def current_user(authorization: str | None) -> tuple[str, str]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Нужна авторизация")
    require_config()
    token = authorization.removeprefix("Bearer ").strip()
    if not token or token.startswith("cv_"):
        raise HTTPException(status_code=401, detail="Сессия недействительна")
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"{SUPABASE_URL}/auth/v1/user", headers=supa_headers(token))
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="Сессия недействительна, войдите заново")
    return r.json()["id"], token


async def authenticate(authorization: str | None) -> AuthContext:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Нужна авторизация")
    credential = authorization.removeprefix("Bearer ").strip()
    if credential.startswith("cv_"):
        require_config()
        headers = service_headers()
        digest = hash_api_key(credential)
        params = f"api_keys?select=user_id&key_hash=eq.{digest}&revoked_at=is.null&limit=1"
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(f"{SUPABASE_URL}/rest/v1/{params}", headers=headers)
        if r.status_code != 200:
            raise HTTPException(status_code=503, detail="Не удалось проверить API-ключ")
        rows = r.json()
        if not rows:
            raise HTTPException(status_code=401, detail="API-ключ недействителен или отозван")
        return AuthContext(user_id=rows[0]["user_id"], credential=digest, api_key=True)
    uid, token = await current_user(authorization)
    return AuthContext(user_id=uid, credential=token, api_key=False)


async def supa_get(token: str, path: str):
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"{SUPABASE_URL}/rest/v1/{path}", headers=supa_headers(token))
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Ошибка базы данных")
    return r.json()



@app.get("/v1/files")
async def list_files(authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    rows = await supa_get(token, f"files?select=id,filename,size_bytes,mime_type,created_at&user_id=eq.{uid}&order=created_at.desc")
    return {"data": rows}


@app.post("/v1/files", status_code=201)
async def upload_file(file: UploadFile = File(...), authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    if not SUPABASE_URL:
        raise HTTPException(status_code=503, detail="Хранилище не настроено")
    if file.size is None:
        raise HTTPException(status_code=400, detail="Не удалось определить размер файла")

    profiles = await supa_get(token, f"profiles?select=plan&id=eq.{uid}")
    if not profiles:
        raise HTTPException(status_code=404, detail="Профиль не найден")
    plans = await supa_get(token, f"plans?select=max_file_mb&id=eq.{profiles[0]['plan']}")
    if not plans:
        raise HTTPException(status_code=404, detail="Тариф не найден")
    max_bytes = int(plans[0]["max_file_mb"]) * 1024 * 1024
    if file.size < 1 or file.size > max_bytes:
        raise HTTPException(status_code=413, detail=f"Размер файла превышает лимит тарифа ({plans[0]['max_file_mb']} МБ)")

    filename = Path(file.filename or "upload.bin").name.replace(chr(92), "_").replace("/", "_").strip()
    if not filename or filename in {".", ".."}:
        filename = "upload.bin"
    storage_path = f"{uid}/{secrets.token_hex(16)}-{filename}"
    encoded_path = quote(storage_path, safe="/")
    content_type = file.content_type or "application/octet-stream"

    async def file_chunks():
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            yield chunk

    async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=180.0)) as client:
        uploaded = await client.post(
            f"{SUPABASE_URL}/storage/v1/object/user-files/{encoded_path}",
            headers={**supa_headers(token), "Content-Type": content_type, "x-upsert": "false"},
            content=file_chunks(),
        )
    if uploaded.status_code not in (200, 201):
        raise HTTPException(status_code=502, detail="Не удалось загрузить файл в хранилище")

    record = {"user_id": uid, "filename": filename, "storage_path": storage_path,
              "size_bytes": file.size, "mime_type": content_type}
    async with httpx.AsyncClient(timeout=10) as client:
        saved = await client.post(f"{SUPABASE_URL}/rest/v1/files",
            headers={**supa_headers(token), "Prefer": "return=representation"}, json=record)
        if saved.status_code not in (200, 201) or not saved.json():
            await client.delete(
                f"{SUPABASE_URL}/storage/v1/object/user-files/{encoded_path}",
                headers=supa_headers(token),
            )
            raise HTTPException(status_code=502, detail="Файл загружен, но запись метаданных не сохранена")
    return {"file": saved.json()[0]}



@app.post("/v1/files/generated", status_code=201)
async def save_generated_file(body: GeneratedFile, authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    profiles = await supa_get(token, f"profiles?select=plan&id=eq.{uid}")
    if not profiles:
        raise HTTPException(status_code=404, detail="Профиль не найден")
    plans = await supa_get(token, f"plans?select=max_file_mb&id=eq.{profiles[0]['plan']}")
    if not plans:
        raise HTTPException(status_code=404, detail="Тариф не найден")

    content = body.content.encode("utf-8")
    max_bytes = int(plans[0]["max_file_mb"]) * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Размер файла превышает лимит тарифа ({plans[0]['max_file_mb']} МБ)")

    filename = Path(body.filename).name.replace(chr(92), "_").replace("/", "_").strip() or "generated.txt"
    storage_path = f"{uid}/{secrets.token_hex(16)}-{filename}"
    encoded_path = quote(storage_path, safe="/")
    async with httpx.AsyncClient(timeout=60) as client:
        uploaded = await client.post(
            f"{SUPABASE_URL}/storage/v1/object/user-files/{encoded_path}",
            headers={**supa_headers(token), "Content-Type": body.mime_type, "x-upsert": "false"},
            content=content,
        )
        if uploaded.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail="Не удалось сохранить сгенерированный файл")
        saved = await client.post(
            f"{SUPABASE_URL}/rest/v1/files",
            headers={**supa_headers(token), "Prefer": "return=representation"},
            json={"user_id": uid, "filename": filename, "storage_path": storage_path,
                  "size_bytes": len(content), "mime_type": body.mime_type},
        )
        if saved.status_code not in (200, 201) or not saved.json():
            await client.delete(f"{SUPABASE_URL}/storage/v1/object/user-files/{encoded_path}",
                                headers=supa_headers(token))
            raise HTTPException(status_code=502, detail="Файл создан, но метаданные не сохранены")
    return {"file": saved.json()[0]}


@app.get("/v1/files/{file_id}/download")
async def download_file(file_id: str, authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    rows = await supa_get(token, f"files?select=id,storage_path,filename&user_id=eq.{uid}&id=eq.{quote(file_id, safe='')}")
    if not rows:
        raise HTTPException(status_code=404, detail="Файл не найден")
    storage_path = quote(rows[0]["storage_path"], safe="/")
    async with httpx.AsyncClient(timeout=10) as client:
        signed = await client.post(
            f"{SUPABASE_URL}/storage/v1/object/sign/user-files/{storage_path}",
            headers=supa_headers(token),
            json={"expiresIn": 300},
        )
    if signed.status_code != 200:
        raise HTTPException(status_code=502, detail="Не удалось создать ссылку на скачивание")
    signed_path = signed.json().get("signedURL")
    if not signed_path:
        raise HTTPException(status_code=502, detail="Хранилище не вернуло подписанную ссылку")
    if signed_path.startswith("http://") or signed_path.startswith("https://"):
        url = signed_path
    elif signed_path.startswith("/storage/v1/"):
        url = f"{SUPABASE_URL}{signed_path}"
    elif signed_path.startswith("/"):
        url = f"{SUPABASE_URL}/storage/v1{signed_path}"
    else:
        url = f"{SUPABASE_URL}/storage/v1/{signed_path}"
    return {"url": url, "expires_in": 300, "filename": rows[0]["filename"]}

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    return {"auth_configured": bool(SUPABASE_URL and SUPABASE_ANON_KEY),
            "model_configured": bool(MODEL_API_BASE_URL and MODEL_API_KEY and MODEL_NAME),
            "api_key_auth_configured": bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)}


@app.get("/v1/models")
async def list_models(authorization: str | None = Header(default=None)):
    await current_user(authorization)
    if not (MODEL_API_BASE_URL and MODEL_API_KEY and MODEL_NAME):
        return {"data": []}
    return {"data": [{"id": MODEL_NAME, "object": "model"}]}


@app.get("/v1/subscription")
async def subscription(authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    profile = await supa_get(token, f"profiles?select=plan,role&id=eq.{uid}")
    if not profile:
        raise HTTPException(status_code=404, detail="Профиль не найден")
    plan = await supa_get(token, f"plans?select=*&id=eq.{profile[0]['plan']}")
    if not plan:
        raise HTTPException(status_code=404, detail="Тариф не найден")
    return {"plan": plan[0], "role": profile[0]["role"]}


@app.get("/v1/usage")
async def usage(authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    period = datetime.now(timezone.utc).date().replace(day=1).isoformat()
    rows = await supa_get(token, f"usage_records?select=requests,tokens&user_id=eq.{uid}&period=eq.{period}")
    return {"period": period, **(rows[0] if rows else {"requests": 0, "tokens": 0})}


@app.get("/v1/keys")
async def list_keys(authorization: str | None = Header(default=None)):
    _, token = await current_user(authorization)
    return {"data": await supa_get(token, "api_keys?select=id,name,key_prefix,created_at,revoked_at&order=created_at.desc")}


@app.post("/v1/keys", status_code=201)
async def create_key(body: KeyCreate, authorization: str | None = Header(default=None)):
    uid, token = await current_user(authorization)
    raw = generate_api_key()
    record = {"user_id": uid, "name": body.name, "key_prefix": raw[:10], "key_hash": hash_api_key(raw)}
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(f"{SUPABASE_URL}/rest/v1/api_keys",
            headers={**supa_headers(token), "Prefer": "return=representation"}, json=record)
    if r.status_code not in (200, 201):
        raise HTTPException(status_code=502, detail="Не удалось сохранить ключ")
    saved = r.json()[0]
    return {"id": saved["id"], "name": saved["name"], "key": raw, "key_prefix": saved["key_prefix"]}


@app.delete("/v1/keys/{key_id}")
async def revoke_key(key_id: str, authorization: str | None = Header(default=None)):
    _, token = await current_user(authorization)
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.patch(f"{SUPABASE_URL}/rest/v1/api_keys?id=eq.{quote(key_id, safe='')}",
            headers={**supa_headers(token), "Prefer": "return=representation"},
            json={"revoked_at": datetime.now(timezone.utc).isoformat()})
    if r.status_code not in (200, 204) or (r.status_code == 200 and not r.json()):
        raise HTTPException(status_code=404, detail="Ключ не найден")
    return {"revoked": True}


async def consume(token: str, requested_tokens: int) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(f"{SUPABASE_URL}/rest/v1/rpc/consume_request",
            headers=supa_headers(token), json={"p_requested_tokens": requested_tokens})
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Ошибка проверки лимитов")
    return r.json()


async def consume_api_key(user_id: str, requested_tokens: int) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(f"{SUPABASE_URL}/rest/v1/rpc/consume_api_key_request",
            headers=service_headers(), json={"p_user_id": user_id, "p_requested_tokens": requested_tokens})
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Ошибка проверки лимитов")
    return r.json()


def quota_error(verdict: dict):
    reason = verdict.get("reason")
    details = {"monthly_limit": "Исчерпан месячный лимит запросов тарифа",
               "token_limit": "Запрос превышает лимит токенов тарифа",
               "rate_limit": "Превышен лимит запросов в минуту"}
    raise HTTPException(status_code=429, detail=details.get(reason, "Запрос отклонён лимитами тарифа"))


@app.post("/v1/chat/completions")
async def chat_completions(req: ChatRequest, authorization: str | None = Header(default=None)):
    auth = await authenticate(authorization)
    verdict = (await consume_api_key(auth.user_id, REQUEST_TOKEN_BUDGET) if auth.api_key
               else await consume(auth.credential, REQUEST_TOKEN_BUDGET))
    if not verdict.get("allowed"):
        quota_error(verdict)
    limit = max(1, int(verdict.get("max_context_messages", 20)))
    messages = [m.model_dump() for m in req.messages[-limit:]]
    provider = None
    api_key = MODEL_API_KEY
    model = req.model or MODEL_NAME
    base_url = MODEL_API_BASE_URL
    if req.provider_id:
        if auth.api_key:
            raise HTTPException(status_code=400, detail="Для пользовательских провайдеров войди через аккаунт COREVA.")
        provider = await owned_provider(auth.credential, auth.user_id, req.provider_id)
        api_key = decrypt_provider_key(provider["secret_ciphertext"])
        model = req.model or provider["model"]
        base_url = provider["base_url"]
    if not (base_url and api_key and model):
        raise HTTPException(status_code=503, detail="Выбери подключённого провайдера и модель в разделе «Провайдеры».")
    provider_name = provider["provider"] if provider else "openai_compatible"
    headers = provider_headers(provider_name, api_key)
    client = httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=120.0))
    if provider_name == "anthropic":
        payload = {"model": model, "max_tokens": 2048, "messages": messages, "stream": True}
        endpoint = f"{base_url}/messages"
    else:
        payload = {"model": model, "messages": messages, "stream": True}
        endpoint = f"{base_url}/chat/completions"
    try:
        request = client.build_request("POST", endpoint, json=payload, headers=headers)
        upstream = await client.send(request, stream=True)
    except httpx.HTTPError:
        await client.aclose()
        raise HTTPException(status_code=502, detail="Провайдер временно недоступен. Проверь соединение и Base URL.")
    if upstream.status_code != 200:
        status = upstream.status_code
        await upstream.aclose()
        await client.aclose()
        if status in (401, 403):
            raise HTTPException(status_code=400, detail="Провайдер отклонил API-ключ или выбранную модель.")
        if status == 429:
            raise HTTPException(status_code=429, detail="У провайдера закончился бесплатный лимит или превышена частота запросов.")
        raise HTTPException(status_code=502, detail=f"Ошибка провайдера (HTTP {status}).")

    async def generate():
        try:
            async for line in upstream.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    event = json.loads(data)
                    if provider_name == "anthropic":
                        delta = event.get("delta", {}).get("text") if event.get("type") == "content_block_delta" else None
                    else:
                        choices = event.get("choices") or []
                        delta = choices[0].get("delta", {}).get("content") if choices else None
                        if isinstance(delta, list):
                            delta = "".join(part.get("text", "") for part in delta if isinstance(part, dict))
                except (ValueError, KeyError, IndexError, AttributeError, TypeError):
                    continue
                if delta:
                    yield delta
        finally:
            await upstream.aclose()
            await client.aclose()
    return StreamingResponse(generate(), media_type="text/plain; charset=utf-8")
