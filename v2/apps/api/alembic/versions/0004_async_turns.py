"""Async turn queue support: persist input text on turns for worker replay."""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Worker needs the original prompt; old rows legitimately carry no input.
    op.add_column(
        "turns",
        sa.Column("input_text", sa.Text(), nullable=False, server_default=""),
    )
    # Partial index keeps the claim query cheap on large queues (best effort:
    # SQLite and PostgreSQL both accept this plain index).
    op.create_index("ix_turns_state", "turns", ["state"])


def downgrade() -> None:
    op.drop_index("ix_turns_state", table_name="turns")
    op.drop_column("turns", "input_text")
