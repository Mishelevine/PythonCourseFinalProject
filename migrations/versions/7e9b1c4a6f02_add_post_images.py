"""add post images

Revision ID: 7e9b1c4a6f02
Revises: 84551b4ab6b4
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7e9b1c4a6f02"
down_revision: str | Sequence[str] | None = "84551b4ab6b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "post_image",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("content_type", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "position", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["post.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index("ix_post_image_post_id", "post_image", ["post_id"])


def downgrade() -> None:
    op.drop_index("ix_post_image_post_id", table_name="post_image")
    op.drop_table("post_image")
