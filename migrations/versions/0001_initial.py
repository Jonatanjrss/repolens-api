"""initial schema"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("repository_url", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "ingestion_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(255), nullable=False, unique=True),
        sa.Column("prefix", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "scan_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("branch", sa.String(255), nullable=False),
        sa.Column("score", sa.Numeric(5, 2), nullable=False),
        sa.Column("schema_version", sa.String(32), nullable=False),
        sa.Column("content_fingerprint", sa.String(64), nullable=False),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "commit_sha"),
    )
    op.create_table(
        "rule_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("scan_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rule_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("points", sa.Numeric(7, 2), nullable=False),
        sa.Column("evidence", postgresql.JSONB()),
        sa.Column("guidance", sa.Text(), nullable=False, server_default=""),
        sa.UniqueConstraint("run_id", "rule_id"),
    )
    op.create_check_constraint("ck_scan_score", "scan_runs", "score >= 0 AND score <= 100")
    op.create_check_constraint(
        "ck_rule_status", "rule_results", "status IN ('passed','failed','skipped')"
    )
    op.create_index(
        "ix_scan_runs_project_received",
        "scan_runs",
        ["project_id", sa.text("received_at DESC"), sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_scan_runs_project_received", table_name="scan_runs")
    op.drop_table("rule_results")
    op.drop_table("scan_runs")
    op.drop_table("ingestion_tokens")
    op.drop_table("projects")
