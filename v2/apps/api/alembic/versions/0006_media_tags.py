"""RFC-0002 M4/M8: sticker tags table and media_assets.scope column.

Also keeps RFC-0001 I12 dialogue turn traceability columns that lived in the
previous 0006 revision, so upgrading from 0005 stays backward compatible.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "media_assets",
        sa.Column("scope", sa.String(16), nullable=False, server_default="global"),
    )
    op.create_index("ix_media_assets_scope", "media_assets", ["scope"])
    op.create_table(
        "sticker_tags",
        sa.Column("id", sa.String(200), primary_key=True),
        sa.Column(
            "asset_id",
            sa.String(200),
            sa.ForeignKey("media_assets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tag", sa.String(64), nullable=False),
        sa.Column("source", sa.String(16), nullable=False, server_default="auto"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("asset_id", "tag", name="uq_sticker_tags_asset_tag"),
    )
    op.create_index("ix_sticker_tags_asset_id", "sticker_tags", ["asset_id"])
    op.create_index("ix_sticker_tags_tag", "sticker_tags", ["tag"])
    # RFC-0001 I12: trace a published dialogue line to its originating turn.
    op.add_column("dialogue_entries", sa.Column("turn_id", sa.String(200), nullable=True))
    op.create_index("ix_dialogue_entries_turn_id", "dialogue_entries", ["turn_id"])


def downgrade() -> None:
    op.drop_index("ix_dialogue_entries_turn_id", table_name="dialogue_entries")
    op.drop_column("dialogue_entries", "turn_id")
    op.drop_index("ix_sticker_tags_tag", table_name="sticker_tags")
    op.drop_index("ix_sticker_tags_asset_id", table_name="sticker_tags")
    op.drop_table("sticker_tags")
    op.drop_index("ix_media_assets_scope", table_name="media_assets")
    op.drop_column("media_assets", "scope")
