# RepoLens API

RepoLens API stores versioned quality reports and exposes project history. It uses
FastAPI, SQLAlchemy async, Alembic, and PostgreSQL.

## Run locally

```bash
docker compose up --build
curl http://localhost:8000/health
```

The API is documented at `/docs` and `/openapi.json`. See `DESIGN.md` and
`openapi.yaml` for the contract and decisions. The first release focuses on secure,
idempotent ingestion; teams, billing, social login, and editing reports are out of
scope.

## Development

Use Python 3.13 and `./.venv/bin/pip install -e '.[dev]'`. Run `ruff check .`,
`mypy app`, and `pytest`.
