FROM node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS frontend-build
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY backend/app/fixtures/acme_onboarding.json backend/app/fixtures/northstar_onboarding.json /build/backend/app/fixtures/
ENV NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:3000"
RUN npm run build

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS python-build
WORKDIR /build
COPY backend/requirements-linux.lock.txt ./
RUN python -m pip wheel --no-cache-dir --no-deps --wheel-dir /wheels -r requirements-linux.lock.txt

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    LLM_MODE=live \
    LLM_LIVE_ENABLED=true

WORKDIR /app/backend

COPY --from=python-build /wheels /wheels
COPY backend/requirements-linux.lock.txt ./
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels -r requirements-linux.lock.txt \
    && rm -rf /wheels \
    && useradd --system --uid 10001 --create-home businessflow
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./alembic.ini
COPY scripts/checkpoint_setup.py /app/scripts/checkpoint_setup.py

COPY --from=frontend-build /build/frontend/out ./static

USER businessflow

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
