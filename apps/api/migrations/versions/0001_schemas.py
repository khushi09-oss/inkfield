"""Schemas and schema versions.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "schema",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_schema"),
        sa.UniqueConstraint("name", name="uq_schema_name"),
    )
    op.create_table(
        "schema_version",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("schema_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_schema_version"),
        sa.ForeignKeyConstraint(["schema_id"], ["schema.id"], name="fk_schema_version_schema_id"),
        sa.UniqueConstraint("schema_id", "version", name="uq_schema_version_schema_id_version"),
    )


def downgrade() -> None:
    op.drop_table("schema_version")
    op.drop_table("schema")
