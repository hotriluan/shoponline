"""TikTok settlement lines keyed by transaction ID, settlement day and order within the day

Revision ID: 0021_tiktok_settlement_line_key
Revises: 0020_order_lookup_indexes
Create Date: 2026-12-17

TikTok lists an order a second time when it settles a later correction, so the transaction ID
alone no longer identifies a line. Rows stored under the old key get the new form, so reading an
already-stored period again matches them instead of adding them twice.
"""

from alembic import op
from sqlalchemy import text

revision = "0021_tiktok_settlement_line_key"
down_revision = "0020_order_lookup_indexes"
branch_labels = None
depends_on = None

TIKTOK_FILE_ROWS = "platform = 'TIKTOK' AND source = 'file'"


def upgrade() -> None:
    op.execute(
        "UPDATE platform_settlement "
        "SET line_key = line_key || '|' || to_char(settled_at, 'YYYY-MM-DD') || '|#1' "
        f"WHERE {TIKTOK_FILE_ROWS} AND position('|' in line_key) = 0"
    )


def downgrade() -> None:
    repeated = op.get_bind().scalar(
        text(
            "SELECT count(*) FROM (SELECT split_part(line_key, '|', 1) FROM platform_settlement "
            f"WHERE {TIKTOK_FILE_ROWS} GROUP BY 1 HAVING count(*) > 1) AS t"
        )
    )
    if repeated:
        raise RuntimeError(
            f"{repeated} TikTok transaction IDs have more than one settlement line; the old key "
            "cannot hold them. Remove the extra lines first."
        )
    op.execute(
        "UPDATE platform_settlement SET line_key = split_part(line_key, '|', 1) "
        f"WHERE {TIKTOK_FILE_ROWS}"
    )
