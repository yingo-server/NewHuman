"""Performance indexes for hot queries (turn_events seq, sessions last_active)."""

from __future__ import annotations

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # MAX(seq) per turn and after_seq resume both hit this composite index.
    op.create_index("ix_turn_events_turn_seq", "turn_events", ["turn_id", "seq"])
    # Session list orders by recency.
    op.create_index("ix_sessions_last_active_at", "sessions", ["last_active_at"])
    # Outbox dispatcher scans by status.
    op.create_index("ix_outbox_status", "outbox", ["status"])


def downgrade() -> None:
    op.drop_index("ix_outbox_status", table_name="outbox")
    op.drop_index("ix_sessions_last_active_at", table_name="sessions")
    op.drop_index("ix_turn_events_turn_seq", table_name="turn_events")
