import shutil
import sqlite3

import pytest
import test_audit_integrity as integrity
import test_concurrent_claims as fixtures

from govbridge.persistence import migration
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.database import connect_database

OWNER = fixtures.OWNER
base_workflow = fixtures.workflow


@pytest.fixture
def legacy_workflow(tmp_path, monkeypatch, request):
    original = migration.MIGRATIONS
    legacy = tmp_path / "legacy_migrations"

    shutil.copytree(original, legacy)

    (legacy / "015_audit_event_integrity.sql").unlink()
    (legacy / "016_audit_replacement_protection.sql").unlink()

    monkeypatch.setattr(migration, "MIGRATIONS", legacy)

    path, wid = request.getfixturevalue("base_workflow")

    with connect_database(path) as db:
        assert migration.schema_version(db) == 14

        integrity.insert_raw(db, wid)

        before = list_audit_events(db, wid, OWNER)

        assert len(before) >= 2

    monkeypatch.setattr(migration, "MIGRATIONS", original)

    return path, wid, before


def test_upgrade_preserves_audit_history(legacy_workflow):
    path, wid, before = legacy_workflow

    with connect_database(path) as db:
        assert migration.migrate(db) == 16

        assert list_audit_events(db, wid, OWNER) == before


def test_upgrade_preserves_workflow_data(legacy_workflow):
    path, wid, _ = legacy_workflow

    with connect_database(path) as db:
        before = [
            tuple(row)
            for row in db.execute(
                "SELECT * FROM workflows WHERE id = ?",
                (wid,),
            )
        ]

        migration.migrate(db)

        after = [
            tuple(row)
            for row in db.execute(
                "SELECT * FROM workflows WHERE id = ?",
                (wid,),
            )
        ]

        assert after == before


def test_upgrade_enforces_new_constraints(legacy_workflow):
    path, wid, before = legacy_workflow

    with connect_database(path) as db:
        migration.migrate(db)

        with pytest.raises(sqlite3.IntegrityError):
            integrity.insert_raw(
                db,
                wid,
                reason_code="SYNTHETIC_INVALID_REASON",
            )

        assert list_audit_events(db, wid, OWNER) == before


def test_upgrade_preserves_sequence_order(legacy_workflow):
    path, wid, before = legacy_workflow

    with connect_database(path) as db:
        migration.migrate(db)

        integrity.insert_raw(db, wid)

        after = list_audit_events(db, wid, OWNER)

        assert after[:-1] == before

        assert after[-1]["sequence"] > before[-1]["sequence"]


def test_upgrade_restart_preserves_history(legacy_workflow):
    path, wid, before = legacy_workflow

    with connect_database(path) as db:
        assert migration.migrate(db) == 16

    with connect_database(path) as db:
        assert migration.schema_version(db) == 16

        assert list_audit_events(db, wid, OWNER) == before

        assert migration.migrate(db) == 16

        assert list_audit_events(db, wid, OWNER) == before


def test_upgrade_database_integrity(legacy_workflow):
    path, _, _ = legacy_workflow

    with connect_database(path) as db:
        migration.migrate(db)

        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
