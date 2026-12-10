# COREVA AI

Независимая AI-платформа. Проект не связан с CustomySeek-Core, Pearlys или CodeGate.

## Структура

- `frontend/` — Next.js 14 + TypeScript, Supabase Auth и интерфейс чата.
- `backend/` — FastAPI, API-ключи, лимиты тарифов и потоковый прокси к выбранному модельному API.
- `backend/tests/` — pytest-тесты API и ключевой логики.
- `backend/evals/` — эталонные задачи и детерминированная оценка ответов модели.
- `supabase/migrations/` — миграции схемы базы данных.
- `docs/ai/` — системные инструкции Астры.

## Backend

Из каталога `backend`:

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
pytest -q
```

Обязательные переменные окружения:
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY` — только на сервере; нужен для проверки хэшей API-ключей и вызова защищённой RPC-функции.
- `MODEL_API_BASE_URL`, `MODEL_API_KEY`, `MODEL_NAME`

Сырые API-ключи пользователей не сохраняются: в базе находится только SHA-256 хэш. Для чата принимаются Supabase Bearer JWT и пользовательские ключи формата `cv_...`.

## Оценка модели

Сначала сформируйте файл predictions.jsonl: по одной JSON-строке на кейс с полями `case_id` и `answer`. Затем выполните:

```bash
python evals/run_eval.py --predictions evals/predictions.jsonl
```

Оценщик сравнивает точные эталонные ответы или обязательные проверяемые утверждения. Он не запускает сгенерированный код и не оценивает «красоту» текста.

## Статус

- [x] Базовый frontend и FastAPI-каркас.
- [x] Проверка пользовательских API-ключей в чате (код).
- [x] Серверная проверка отзыва ключа и SHA-256 хэша.
- [x] Общий месячный и поминутный лимит для JWT и API-ключей (миграция применена).
- [x] Первичный набор backend-тестов и reference-based eval cases.
- [x] Private Storage bucket, per-user Storage policies, upload, generated text artifact persistence and signed download URLs.
- [x] Технический план LoRA/QLoRA и предварительная оценка стоимости (обучение не запускалось).
- [ ] Запуск pytest и frontend build в CI/локальной среде.
- [ ] Подключение провайдера модели и секретов в Render.
- [ ] Админ-панель и платежи.
- [ ] Выбор workspace Render владельцем.
- [ ] Обучение собственной модели — не запускалось.

Секреты не коммитить. Все ключи передавать только через переменные окружения.
