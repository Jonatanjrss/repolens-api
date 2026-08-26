# RepoLens API implementation checklist

This checklist is the execution order. At this design stage all implementation
items are pending; they will be marked `[x]` only after verification.

## Slice 1 — health and minimal ingestion

- [x] Create `pyproject.toml`, Python 3.13 dependency groups, Ruff, strict mypy,
  pytest and coverage configuration.
- [x] Add FastAPI application with `/health` and PostgreSQL-backed `/ready`.
- [x] Add settings via Pydantic Settings and safe startup/shutdown database wiring.
- [x] Add initial Alembic migration for projects, tokens, runs, and rule results.
- [x] Add project/token domain models and token hashing/verification.
- [x] Add minimal `POST /v1/projects/{id}/runs` with schema validation,
  authentication, fingerprinting, idempotency, conflict handling, and atomic writes.
- [x] Add unit tests for validation, fingerprinting, auth, and ingestion rules.
- [x] Add PostgreSQL integration fixture and tests for migration, ingestion,
  duplicate retries, and concurrent same-commit requests.
- [x] Save and verify the generated OpenAPI contract/snapshot.

## Slice 2 — project lifecycle

- [x] Implement admin-authenticated project creation and token issuance.
- [x] Return the raw token exactly once; verify no plaintext token reaches DB/logs.
- [x] Implement project deletion, token revocation, and hidden-project behavior.
- [x] Implement the uniform error envelope and request IDs.
- [x] Add lifecycle and security regression tests.

## Slice 3 — querying

- [x] Implement project-scoped run listing with signed cursor pagination.
- [x] Implement project-scoped run detail and inaccessible-resource behavior.
- [x] Add ordering, cursor tampering, limit, and isolation tests.

## Slice 4 — trends

- [x] Implement score history and per-rule summary with bounded date filters.
- [x] Add deterministic unit tests.
- [ ] Add/verify indexes using query plans where useful.

## Slice 5 — operations and delivery

- [x] Add body-size enforcement, basic ingestion rate limiting, request IDs, and
  secret/payload-safe logging configuration.
  and secret/payload redaction.
- [x] Add multi-stage non-root Dockerfile and one-command PostgreSQL Compose setup.
- [x] Add real HTTP examples/collection and README in English plus Portuguese summary.
- [x] Add `.env.example`, `.editorconfig`, `pre-commit`, MIT `LICENSE`,
  `CONTRIBUTING.md`, `SECURITY.md`, changelog, Dependabot, and GitHub security config.
- [x] Add GitHub Actions for lint, strict types, unit/integration tests, migration
  from zero, OpenAPI contract check, and image build.
- [ ] Run Ruff format/check, strict mypy, full tests with coverage >=85%, image build,
  and Compose smoke test.
- [ ] Review the complete checklist, mark every verified item `[x]`, and report the
  exact commands/results.
