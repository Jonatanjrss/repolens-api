# RepoLens API — Contract and design

This document is the implementation contract for the first release. It is deliberately
specific to RepoLens and does not prescribe a generic framework architecture.

## HTTP contract

Base URL: `/`. JSON is UTF-8. Every response may contain `X-Request-ID`; clients may
send that header and the API preserves it after validating its length and characters.
Timestamps are ISO-8601 UTC strings ending in `Z`.

### Uniform errors

All errors use:

```json
{
  "error": {
    "code": "invalid_request",
    "message": "Request validation failed",
    "request_id": "8f6d...",
    "details": [{"field": "schema_version", "reason": "unsupported"}]
  }
}
```

`details` is optional and contains no secrets or submitted payload. Stable error codes
are: `invalid_request`, `authentication_required`, `authentication_failed`,
`not_found`, `conflict`, `payload_too_large`, `unsupported_schema`, `rate_limited`,
and `service_unavailable`.

### Resources and endpoints

#### `GET /health`

Liveness only; does not access PostgreSQL. Returns `200`:

```json
{"status":"ok"}
```

#### `GET /ready`

Checks the database connection and returns `200` with `{"status":"ready"}` or
`503` with the uniform `service_unavailable` error. It must have a short timeout.

#### `POST /v1/projects`

Creates a project. Authentication: administrative bootstrap credential in the
environment (`ADMIN_API_KEY`), supplied as `X-Admin-Key`.

Request (`Content-Type: application/json`):

```json
{"name":"RepoLens API","slug":"repolens-api","repository_url":"https://github.com/acme/repolens-api"}
```

`name` is 1–120 characters; `slug` is lowercase ASCII kebab-case, 1–64 characters;
`repository_url` is optional and must be an HTTP(S) URL. Returns `201`:

```json
{"id":"018f2d5e-...","name":"RepoLens API","slug":"repolens-api","repository_url":"https://github.com/acme/repolens-api","created_at":"2026-08-26T18:00:00Z"}
```

Duplicate slug returns `409 conflict`.

#### `POST /v1/projects/{project_id}/tokens`

Creates an ingestion token. Authentication: `X-Admin-Key`. Returns `201` exactly
once with the secret:

```json
{"id":"018f2d61-...","prefix":"rlk_7F3A9C","token":"rlk_7F3A9C....","created_at":"2026-08-26T18:00:00Z"}
```

The token is never returned again, persisted in plaintext, or logged. A missing
project returns `404`.

#### `POST /v1/projects/{project_id}/runs`

Creates or idempotently accepts a run. Authentication: `Authorization: Bearer <token>`.
The bearer token must belong to the path project and not be revoked.

Request:

```json
{
  "commit_sha":"0123456789abcdef0123456789abcdef01234567",
  "branch":"main",
  "score":92.5,
  "schema_version":"1",
  "scanned_at":"2026-08-26T17:59:00Z",
  "results":[
    {"rule_id":"SEC001","status":"passed","points":10,"evidence":"No secret detected","guidance":""}
  ]
}
```

`commit_sha` is 40–64 hexadecimal characters; `branch` is 1–255 characters;
`score` is 0–100; supported `schema_version` is `"1"`; `results` has at most
10,000 items and each evidence/guidance field has a bounded size. The whole request
is limited by configuration (default 1 MiB) before parsing.

Returns `201` for a new run and `200` for a byte-equivalent retry, both with:

```json
{"id":"018f2d70-...","project_id":"018f2d5e-...","commit_sha":"012345...","branch":"main","score":92.5,"schema_version":"1","scanned_at":"2026-08-26T17:59:00Z","received_at":"2026-08-26T18:00:00Z","results":[...]}
```

The idempotency key is `(project_id, commit_sha)`. Same key with a different
canonical content fingerprint returns `409 conflict`; unsupported schema returns
`422 unsupported_schema`; malformed data returns `422 invalid_request`; missing,
invalid, or revoked credentials return `401`; rate limiting returns `429` with
`Retry-After`.

#### `GET /v1/projects/{project_id}/runs?limit=50&cursor=...`

Authentication: valid project bearer token. `limit` defaults to 50 and is 1–100.
Results are ordered by `(received_at DESC, id DESC)`. The response is:

```json
{"items":[{"id":"018f...","commit_sha":"012345...","branch":"main","score":92.5,"schema_version":"1","scanned_at":"...","received_at":"..."}],"next_cursor":"opaque-or-null"}
```

The cursor is opaque, signed, and encodes the last ordering tuple. Invalid cursors
return `400 invalid_request`. The project must match the token.

#### `GET /v1/runs/{run_id}`

Authentication: valid bearer token for the run's project. Returns the complete run
and rule results; unknown or inaccessible IDs return `404`.

#### `GET /v1/projects/{project_id}/trends?from=...&to=...`

Authentication: valid project bearer token. Dates are optional UTC instants. Returns:

```json
{"project_id":"018f...","points":[{"commit_sha":"012345...","score":92.5,"scanned_at":"..."}],"rule_summary":[{"rule_id":"SEC001","passed":12,"failed":1,"skipped":0}]}
```

#### `DELETE /v1/projects/{project_id}`

Authentication: `X-Admin-Key`. Soft-deletes the project and revokes its tokens;
subsequent project-scoped reads and ingestion return `404`. Returns `204` and is
idempotent for an existing project.

## Relational model

PostgreSQL, UUID primary keys generated by the application, `TIMESTAMPTZ` values in
UTC, and `JSONB` only for rule evidence where structured evidence is needed.

```text
projects
  id uuid PK
  name varchar(120) NOT NULL
  slug varchar(64) NOT NULL UNIQUE
  repository_url text NULL
  created_at timestamptz NOT NULL
  deleted_at timestamptz NULL

ingestion_tokens
  id uuid PK
  project_id uuid NOT NULL FK projects(id) ON DELETE CASCADE
  token_hash varchar(255) NOT NULL UNIQUE
  prefix varchar(32) NOT NULL
  created_at timestamptz NOT NULL
  revoked_at timestamptz NULL

scan_runs
  id uuid PK
  project_id uuid NOT NULL FK projects(id) ON DELETE CASCADE
  commit_sha varchar(64) NOT NULL
  branch varchar(255) NOT NULL
  score numeric(5,2) NOT NULL CHECK (score >= 0 AND score <= 100)
  schema_version varchar(32) NOT NULL
  content_fingerprint char(64) NOT NULL
  scanned_at timestamptz NOT NULL
  received_at timestamptz NOT NULL
  UNIQUE(project_id, commit_sha)

rule_results
  id uuid PK
  run_id uuid NOT NULL FK scan_runs(id) ON DELETE CASCADE
  rule_id varchar(128) NOT NULL
  status varchar(16) NOT NULL CHECK (status IN ('passed','failed','skipped'))
  points numeric(7,2) NOT NULL
  evidence jsonb NULL
  guidance text NOT NULL DEFAULT ''
  UNIQUE(run_id, rule_id)
```

Indexes: `(project_id, received_at DESC, id DESC)` on `scan_runs`, `(run_id)` on
`rule_results`, and a partial active-token index on `(project_id)` where `revoked_at`
is null. Soft-deleted projects are excluded by application queries; slug uniqueness
remains global to avoid ambiguous historical references.

## Invariants and transaction boundaries

- A run belongs to exactly one project and can only be read or written with that
  project's active token.
- A token hash is unique; plaintext exists only in the token-creation response.
- `(project_id, commit_sha)` identifies one immutable run.
- An identical retry returns the existing run; differing content for that key is a
  conflict. The database unique constraint is the final concurrency guard.
- A run and all its rule results commit atomically; no partially visible run exists.
- Runs and results are immutable. Project deletion revokes tokens and hides all
  project data in one transaction.
- Create-project is one transaction. Token creation is one transaction. Reads use
  read-only transactions/session scope.

Ingestion flow: authenticate and enforce payload limits, validate schema and compute
the canonical fingerprint, begin a transaction, insert the run, insert all results,
commit; on unique violation fetch the existing row and compare fingerprints. Never
hold a transaction while performing network I/O.

## Authentication and basic threats

Project ingestion uses random high-entropy bearer tokens (`rlk_` plus at least 32
random bytes), stored with Argon2id (or an equivalent slow password hash) and a
non-secret prefix for lookup. Admin operations use a separately configured API key,
hashed at startup where practical, and constant-time comparison. TLS is expected at
the deployment boundary.

Threat controls include payload/body limits, strict Pydantic validation, rate limiting
per token prefix/IP, generic auth failures, no secret/payload logging, SQLAlchemy
parameterization, signed cursors, bounded query limits, dependency pinning, and
non-root containers. Basic threat cases covered: token theft (revocation and TLS),
credential enumeration (uniform `401`), replay (idempotency), duplicate races (DB
constraint), oversized JSON (early `413`), SQL/JSON injection (validation and bound
parameters), cursor tampering (signature), and cross-project access (token scope).

## Vertical-slice plan

1. **Slice 1 — health and minimal ingestion:** project/token/run schema, `/health`,
   `/ready`, one project fixture, token authentication, minimal report ingestion,
   idempotency, first migration, PostgreSQL integration tests, OpenAPI snapshot.
2. **Slice 2 — project lifecycle:** project creation, token issuance/revocation
   behavior, soft deletion, admin authentication, error envelope.
3. **Slice 3 — querying:** stable cursor pagination and run detail with project
   scoping.
4. **Slice 4 — quality history:** trends and rule summary, indexes, date filters.
5. **Slice 5 — operational hardening:** rate limiting, request IDs/JSON logs,
   payload limits, security headers, Docker Compose and CI quality gates.

Each slice includes its migration, application/API code, unit tests, PostgreSQL
integration tests, and updated examples/OpenAPI contract. Migrations and code are
implemented together after approval.

## Test matrix

| Area | Test | Level | Acceptance signal |
|---|---|---|---|
| Health | health is 200 without DB; ready is 503 when DB is unavailable | API/integration | exact status/error contract |
| Auth | missing, malformed, wrong-project, invalid, revoked token; admin key failures | API | all are safe `401`/`404` |
| Ingestion | valid report, unsupported schema, malformed fields, oversized body | API | `201`/`422`/`413` |
| Idempotency | identical retry; same commit with changed body | PostgreSQL integration | `200` existing / `409`, one run |
| Concurrency | two simultaneous same-commit requests | PostgreSQL integration | one run and consistent responses |
| Atomicity | result insert failure rolls back run | integration | zero partial rows |
| Queries | cursor order, limits, invalid/tampered cursor, project isolation | integration | stable complete traversal |
| Trends | date bounds, scores, per-rule counts | unit/integration | deterministic aggregates |
| Migrations | empty database upgrade to head and downgrade smoke | PostgreSQL | clean migration history |
| Contract | checked-in OpenAPI snapshot and intentional-diff test | unit/CI | undocumented changes fail |
| Quality | Ruff, strict mypy, coverage >=85%, image build, Compose smoke | CI | all gates green |

