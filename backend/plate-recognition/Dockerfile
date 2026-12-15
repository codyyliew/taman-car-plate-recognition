FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev
ENV PATH="/app/.venv/bin:$PATH"
RUN mkdir -p /var/lib/plate-recognition && chown nobody /var/lib/plate-recognition
ENV HOME=/var/lib/plate-recognition
ENV ALLOWLIST_PATH=/var/lib/plate-recognition/allowlist.sqlite3
ENV EVENT_OUTBOX_PATH=/var/lib/plate-recognition/event-outbox.sqlite3
VOLUME /var/lib/plate-recognition
USER nobody
CMD ["python", "-m", "backend.main"]
