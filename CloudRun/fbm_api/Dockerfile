FROM python:3.12.5 AS builder

RUN apt-get update && apt-get install -y \
    pipx \
    && rm -rf /var/lib/apt/lists/*

RUN pipx ensurepath
RUN pipx install poetry==1.8.4

ENV POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=1 \
    POETRY_VIRTUALENVS_CREATE=1 \
    POETRY_CACHE_DIR=/tmp/poetry_cache \
    PATH=$PATH:/root/.local/bin

WORKDIR /app
COPY pyproject.toml poetry.lock ./
RUN poetry install --no-root && rm -rf $POETRY_CACHE_DIR

FROM python:3.12.5-slim
COPY --from=builder /app/.venv /app/.venv
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH=$PATH:/app/.venv/bin

WORKDIR /app

# Accept environment argument for the appropriate .env file
ARG ENV_FILE

COPY . .

# Copy the environment-specific .env file into the container
COPY ${ENV_FILE} .env

# Remove unnecessary .env files
RUN rm -f .env.DEV .env.PROD


EXPOSE 8080/tcp
SHELL ["/bin/sh", "-c"]
ENTRYPOINT uvicorn app:app \
    --host=0.0.0.0 \
    --port=8080 \