"""TikTok settlement rows stored under the bare transaction ID move to the day-qualified key, so
reading the same file again after the upgrade matches them instead of adding them twice."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from shoponline.db.models import ImportBatch
from shoponline.db.session import session_factory
from shoponline.reconcile.report_ingest import ingest_settlement
from tests.conftest import ROOT
from tests.fixtures.build_fixtures import tiktok_settlement_file, tiktok_settlement_row

BEFORE = "0020_order_lookup_indexes"


@pytest.fixture
def alembic_cfg(db_engine):
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = db_engine.url.render_as_string(hide_password=False)
    yield cfg
    command.upgrade(cfg, "head")
    with db_engine.begin() as conn:
        conn.execute(text("DELETE FROM platform_settlement"))
        conn.execute(text("DELETE FROM import_batch WHERE kind = 'mig-settlement'"))


def _keys(conn) -> list[tuple[str, str]]:
    return [
        tuple(r)
        for r in conn.execute(
            text("SELECT platform, line_key FROM platform_settlement ORDER BY platform, line_key")
        )
    ]


def test_upgrade_rewrites_only_tiktok_file_keys_and_downgrade_restores_them(db_engine, alembic_cfg):
    command.downgrade(alembic_cfg, BEFORE)
    with db_engine.begin() as conn:
        batch = conn.execute(
            text(
                "INSERT INTO import_batch (kind, file_name, sha256, stored_path, imported_by,"
                " new_count, updated_count, unchanged_count)"
                " VALUES ('mig-settlement', 'f', 'x', 'p', 't', 0, 0, 0) RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO platform_settlement (platform, platform_order_id, line_key, amount,"
                " settled_at, source, import_batch_id) VALUES"
                " ('TIKTOK', '111', '111', 100, '2026-12-09', 'file', :b),"
                " ('SHOPEE', 'S1', 'S1|2026-12-09|x|5|#1', 5, '2026-12-09', 'file', :b)"
            ),
            {"b": batch},
        )
    command.upgrade(alembic_cfg, "0021_tiktok_settlement_line_key")
    with db_engine.begin() as conn:
        assert _keys(conn) == [
            ("SHOPEE", "S1|2026-12-09|x|5|#1"),
            ("TIKTOK", "111|2026-12-09|#1"),
        ]
    command.downgrade(alembic_cfg, BEFORE)
    with db_engine.begin() as conn:
        assert ("TIKTOK", "111") in _keys(conn)


def test_a_file_read_before_the_upgrade_is_not_added_twice_after_it(
    db_engine, alembic_cfg, tmp_path
):
    command.downgrade(alembic_cfg, BEFORE)
    with db_engine.begin() as conn:
        batch = conn.execute(
            text(
                "INSERT INTO import_batch (kind, file_name, sha256, stored_path, imported_by,"
                " new_count, updated_count, unchanged_count)"
                " VALUES ('mig-settlement', 'f', 'x', 'p', 't', 0, 0, 0) RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO platform_settlement (platform, platform_order_id, line_key, amount,"
                " settled_at, source, import_batch_id)"
                " VALUES ('TIKTOK', '111', '111', 97352, '2026-12-14', 'file', :b)"
            ),
            {"b": batch},
        )
    command.upgrade(alembic_cfg, "head")
    path = tiktok_settlement_file(
        tmp_path / "t.xlsx",
        [
            tiktok_settlement_row("111", "-85", settled="2026/12/15"),
            tiktok_settlement_row("111", "97352", settled="2026/12/14"),
        ],
    )
    with session_factory(alembic_cfg.attributes["database_url"])() as session:
        record = ImportBatch(
            kind="mig-settlement",
            file_name=path.name,
            sha256="0" * 64,
            stored_path=str(path),
            imported_by="t",
        )
        result = ingest_settlement(session, record, "t")
        session.commit()
    assert (result.new, result.unchanged) == (1, 1)
    with db_engine.begin() as conn:
        assert conn.execute(text("SELECT sum(amount) FROM platform_settlement")).scalar() == 97267


def test_downgrade_refuses_when_an_order_has_a_correction_line(db_engine, alembic_cfg):
    with db_engine.begin() as conn:
        batch = conn.execute(
            text(
                "INSERT INTO import_batch (kind, file_name, sha256, stored_path, imported_by,"
                " new_count, updated_count, unchanged_count)"
                " VALUES ('mig-settlement', 'f', 'x', 'p', 't', 0, 0, 0) RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO platform_settlement (platform, platform_order_id, line_key, amount,"
                " settled_at, source, import_batch_id) VALUES"
                " ('TIKTOK', '1', '1|2026-12-14|#1', 97352, '2026-12-14', 'file', :b),"
                " ('TIKTOK', '1', '1|2026-12-15|#1', -85, '2026-12-15', 'file', :b)"
            ),
            {"b": batch},
        )
    with pytest.raises(RuntimeError, match="more than one settlement line"):
        command.downgrade(alembic_cfg, BEFORE)
