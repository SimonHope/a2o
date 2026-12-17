FROM node:26-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ .
RUN npm run build

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY kacc_web ./kacc_web
COPY --from=web /web/dist ./web/dist
ENV PATH="/app/.venv/bin:$PATH"
USER nobody
CMD ["uvicorn", "kacc_web.main:app", "--host", "0.0.0.0", "--port", "8000"]
