import hashlib
import json
import logging
import logging.config
import time
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import desc, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import Settings, get_settings
from app.cursors import decode_cursor, encode_cursor
from app.db import get_session
from app.models import IngestionToken, Project, RuleResult, ScanRun
from app.schemas import (
    ProjectCreate,
    ProjectOut,
    RuleSummary,
    RunIn,
    RunOut,
    RunPage,
    TokenOut,
    TrendPoint,
    TrendsOut,
)
from app.security import new_token, verify_secret

app = FastAPI(title="RepoLens API", version="1.0.0")
logger = logging.getLogger("repolens")
rate_buckets: dict[str, list[float]] = {}


@app.middleware("http")
async def payload_limit(request: Request, call_next: object) -> Response:
    maximum = get_settings().max_payload_bytes
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > maximum:
        return Response(
            '{"error":{"code":"payload_too_large","message":"Payload too large"}}',
            status_code=413,
            media_type="application/json",
        )
    return await call_next(request)  # type: ignore[operator, no-any-return]


Session = Annotated[AsyncSession, Depends(get_session)]
admin_header = APIKeyHeader(name="X-Admin-Key", auto_error=False, scheme_name="AdminKey")
bearer = HTTPBearer(auto_error=False, scheme_name="BearerAuth")


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    code = str(exc.detail) if isinstance(exc.detail, str) else "invalid_request"
    messages = {"not_found": "Resource not found", "conflict": "Resource conflict"}
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": code,
                "message": messages.get(code, code.replace("_", " ").title()),
                "request_id": request.headers.get("X-Request-ID", "unknown"),
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"field": ".".join(str(part) for part in error["loc"]), "reason": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "invalid_request",
                "message": "Request validation failed",
                "request_id": request.headers.get("X-Request-ID", "unknown"),
                "details": details,
            }
        },
    )


@app.middleware("http")
async def request_context(request: Request, call_next: object) -> Response:
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))[:128]
    response = await call_next(request)  # type: ignore[operator]
    response.headers["X-Request-ID"] = request_id
    return response  # type: ignore[no-any-return]


@app.middleware("http")
async def ingestion_rate_limit(request: Request, call_next: object) -> Response:
    if request.method == "POST" and request.url.path.endswith("/runs"):
        key = request.client.host if request.client else "unknown"
        current = time.monotonic()
        bucket = [stamp for stamp in rate_buckets.get(key, []) if current - stamp < 60]
        if len(bucket) >= get_settings().rate_limit_per_minute:
            return Response(
                '{"error":{"code":"rate_limited","message":"Too many requests"}}',
                status_code=429,
                media_type="application/json",
                headers={"Retry-After": "60"},
            )
        bucket.append(current)
        rate_buckets[key] = bucket
    return await call_next(request)  # type: ignore[operator, no-any-return]


def now() -> datetime:
    return datetime.now(UTC)


async def admin_key(
    x_admin_key: Annotated[str | None, Depends(admin_header)] = None,
    settings: Settings = Depends(get_settings),
) -> None:
    if x_admin_key is None or not verify_secret(
        x_admin_key, hash_for_admin(settings.admin_api_key)
    ):
        raise HTTPException(status_code=401, detail="authentication_failed")


def hash_for_admin(value: str) -> str:
    # Deterministic salt keeps startup verification cheap and avoids storing an admin secret.
    import base64
    import hashlib

    salt = hashlib.sha256(b"repolens-admin-salt").digest()[:16]
    return f"pbkdf2_sha256$310000${base64.urlsafe_b64encode(salt).decode()}${hashlib.pbkdf2_hmac('sha256', value.encode(), salt, 310000).hex()}"


async def project_token(
    project_id: uuid.UUID,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
    session: AsyncSession = Depends(get_session),
) -> IngestionToken:
    if credentials is None:
        raise HTTPException(status_code=401, detail="authentication_required")
    token = credentials.credentials
    rows = (
        await session.execute(
            select(IngestionToken).where(
                IngestionToken.project_id == project_id, IngestionToken.revoked_at.is_(None)
            )
        )
    ).scalars()
    for candidate in rows:
        if verify_secret(token, candidate.token_hash):
            project = await session.get(Project, project_id)
            if project is not None and project.deleted_at is None:
                return candidate
    raise HTTPException(status_code=401, detail="authentication_failed")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready(session: Session) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="service_unavailable") from exc
    return {"status": "ready"}


@app.post(
    "/v1/projects", response_model=ProjectOut, status_code=201, dependencies=[Depends(admin_key)]
)
async def create_project(body: ProjectCreate, session: Session) -> Project:
    project = Project(
        id=uuid.uuid4(),
        name=body.name,
        slug=body.slug,
        repository_url=str(body.repository_url) if body.repository_url else None,
        created_at=now(),
    )
    session.add(project)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="conflict") from exc
    return project


@app.post(
    "/v1/projects/{project_id}/tokens",
    response_model=TokenOut,
    status_code=201,
    dependencies=[Depends(admin_key)],
)
async def create_token(project_id: uuid.UUID, session: Session) -> TokenOut:
    project = await session.get(Project, project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(status_code=404, detail="not_found")
    raw, prefix, token_hash = new_token()
    created = now()
    token = IngestionToken(
        id=uuid.uuid4(),
        project_id=project_id,
        token_hash=token_hash,
        prefix=prefix,
        created_at=created,
    )
    session.add(token)
    await session.commit()
    return TokenOut(id=token.id, prefix=prefix, token=raw, created_at=created)


@app.post(
    "/v1/projects/{project_id}/runs",
    response_model=RunOut,
    responses={200: {"model": RunOut}},
    dependencies=[Depends(project_token)],
)
async def ingest_run(
    project_id: uuid.UUID, body: RunIn, session: Session, request: Request
) -> RunOut | Response:
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    received = now()
    run = ScanRun(
        id=uuid.uuid4(),
        project_id=project_id,
        commit_sha=body.commit_sha.lower(),
        branch=body.branch,
        score=body.score,
        schema_version=body.schema_version,
        content_fingerprint=fingerprint,
        scanned_at=body.scanned_at,
        received_at=received,
    )
    run.results = [
        RuleResult(
            id=uuid.uuid4(),
            rule_id=item.rule_id,
            status=item.status,
            points=item.points,
            evidence=item.evidence,
            guidance=item.guidance,
        )
        for item in body.results
    ]
    session.add(run)
    try:
        await session.commit()
        persisted = (
            await session.execute(
                select(ScanRun).options(selectinload(ScanRun.results)).where(ScanRun.id == run.id)
            )
        ).scalar_one()
        return RunOut.model_validate(persisted)
    except IntegrityError as exc:
        await session.rollback()
        existing = (
            await session.execute(
                select(ScanRun)
                .options(selectinload(ScanRun.results))
                .where(
                    ScanRun.project_id == project_id, ScanRun.commit_sha == body.commit_sha.lower()
                )
            )
        ).scalar_one()
        if existing.content_fingerprint != fingerprint:
            raise HTTPException(status_code=409, detail="conflict") from exc
        return Response(
            content=RunOut.model_validate(existing).model_dump_json(),
            status_code=200,
            media_type="application/json",
        )


@app.get("/v1/projects/{project_id}/runs", response_model=RunPage)
async def list_runs(
    project_id: uuid.UUID,
    session: Session,
    _: IngestionToken = Depends(project_token),
    limit: int = 50,
    cursor: str | None = None,
) -> RunPage:
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="invalid_request")
    query = (
        select(ScanRun)
        .options(selectinload(ScanRun.results))
        .where(ScanRun.project_id == project_id)
        .order_by(desc(ScanRun.received_at), desc(ScanRun.id))
        .limit(limit + 1)
    )
    if cursor:
        try:
            raw_cursor = decode_cursor(cursor, get_settings().cursor_secret)
            received_text, id_text = raw_cursor.split("|", 1)
            received = datetime.fromisoformat(received_text)
            last_id = uuid.UUID(id_text)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid_request") from exc
        query = query.where(
            (ScanRun.received_at < received)
            | ((ScanRun.received_at == received) & (ScanRun.id < last_id))
        )
    rows = list((await session.execute(query)).scalars())
    next_cursor = None
    if len(rows) > limit:
        last = rows.pop()
        next_cursor = encode_cursor(
            f"{last.received_at.isoformat()}|{last.id}", get_settings().cursor_secret
        )
    return RunPage(items=[RunOut.model_validate(row) for row in rows], next_cursor=next_cursor)


@app.get("/v1/projects/{project_id}/trends", response_model=TrendsOut)
async def trends(
    project_id: uuid.UUID,
    session: Session,
    _: IngestionToken = Depends(project_token),
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
) -> TrendsOut:
    query = select(ScanRun).where(ScanRun.project_id == project_id).order_by(ScanRun.scanned_at)
    if from_:
        query = query.where(ScanRun.scanned_at >= from_)
    if to:
        query = query.where(ScanRun.scanned_at <= to)
    runs = list((await session.execute(query)).scalars())
    summary_query = (
        select(RuleResult.rule_id, RuleResult.status, func.count())
        .join(ScanRun, RuleResult.run_id == ScanRun.id)
        .where(ScanRun.project_id == project_id)
        .group_by(RuleResult.rule_id, RuleResult.status)
    )
    summary: dict[str, dict[str, int]] = {}
    for rule_id, status_name, count in (await session.execute(summary_query)).all():
        summary.setdefault(rule_id, {"passed": 0, "failed": 0, "skipped": 0})[status_name] = count
    return TrendsOut(
        project_id=project_id,
        points=[
            TrendPoint(commit_sha=r.commit_sha, score=r.score, scanned_at=r.scanned_at)
            for r in runs
        ],
        rule_summary=[
            RuleSummary(rule_id=rule_id, **counts) for rule_id, counts in summary.items()
        ],
    )


@app.get("/v1/runs/{run_id}", response_model=RunOut)
async def get_run(
    run_id: uuid.UUID,
    session: Session,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
) -> RunOut:
    run = (
        await session.execute(
            select(ScanRun).options(selectinload(ScanRun.results)).where(ScanRun.id == run_id)
        )
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="not_found")
    await project_token(run.project_id, credentials, session)
    return RunOut.model_validate(run)


@app.delete("/v1/projects/{project_id}", status_code=204, dependencies=[Depends(admin_key)])
async def delete_project(project_id: uuid.UUID, session: Session) -> Response:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="not_found")
    project.deleted_at = now()
    await session.execute(
        text(
            "UPDATE ingestion_tokens SET revoked_at = :at WHERE project_id = :id AND revoked_at IS NULL"
        ),
        {"at": project.deleted_at, "id": project_id},
    )
    await session.commit()
    return Response(status_code=204)
