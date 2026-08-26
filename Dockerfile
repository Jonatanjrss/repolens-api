FROM python:3.13-slim AS builder
WORKDIR /build
COPY pyproject.toml .
RUN pip install --no-cache-dir --target=/build/deps .
FROM python:3.13-slim
RUN useradd --create-home appuser
WORKDIR /app
ENV PYTHONPATH=/app
COPY --from=builder /build/deps /usr/local/lib/python3.13/site-packages
COPY --from=builder /build/deps/bin /usr/local/bin
COPY app app
COPY migrations migrations
COPY alembic.ini .
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
