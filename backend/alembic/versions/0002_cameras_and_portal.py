"""Add classroom CCTV cameras, multi-embedding vectors, and scan quality diagnostics.

Revision ID: 0002_cameras_and_portal
Revises: 0001_initial_schema
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_cameras_and_portal"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "student_embeddings",
        sa.Column("extra_embeddings_json", sa.Text(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "class_sessions",
        sa.Column("scan_quality_json", sa.Text(), nullable=True),
    )
    op.create_table(
        "classroom_cameras",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("room", sa.String(length=64), nullable=False),
        sa.Column("camera_type", sa.String(length=32), nullable=False),
        sa.Column("stream_url", sa.String(length=512), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_status", sa.String(length=32), nullable=False),
        sa.Column("last_captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_classroom_cameras_room", "classroom_cameras", ["room"])


def downgrade() -> None:
    op.drop_index("ix_classroom_cameras_room", table_name="classroom_cameras")
    op.drop_table("classroom_cameras")
    op.drop_column("class_sessions", "scan_quality_json")
    op.drop_column("student_embeddings", "extra_embeddings_json")
