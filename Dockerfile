FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
WORKDIR /srv
ENV UV_PROJECT_ENVIRONMENT=/opt/resolve PATH="/opt/resolve/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hin ffmpeg && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev && python -c "from jwt import encode, decode, InvalidTokenError"
COPY . .
USER 10001
CMD ["uvicorn","app.main:api","--host","0.0.0.0","--port","8000","--no-access-log"]
