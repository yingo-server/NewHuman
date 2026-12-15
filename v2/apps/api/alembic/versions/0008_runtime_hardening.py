"""Runtime hardening: outbox lease fencing and turn trace id.

Adds optimistic-concurrency fields used by the standalone worker so that two
workers cannot deliver the same outbox segment, and records the end-to-end
trace id on turns.

Revision ID: 0008
Revises: 0007
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("outbox", sa.Column("lease_owner", sa.String(200), nullable=True))
    op.add_column("outbox", sa.Column("lease_fencing", sa.Integer(), nullable=True))
    op.add_column("turns", sa.Column("trace_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("turns", "trace_id")
    op.drop_column("outbox", "lease_fencing")
    op.drop_column("outbox", "lease_owner")
