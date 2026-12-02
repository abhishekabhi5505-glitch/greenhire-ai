FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN useradd -m app && mkdir -p storage/uploads && chown -R app storage && chmod +x start.sh
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# start.sh drops to the "app" user before running anything (see the comment in that file)
ENTRYPOINT ["/app/start.sh"]
CMD ["web"]
