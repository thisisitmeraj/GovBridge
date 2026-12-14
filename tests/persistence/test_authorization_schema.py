import sqlite3

import pytest

from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate


@pytest.fixture
def db(tmp_path):
    with connect_database(tmp_path / "test.db") as connection:
        migrate(connection)

        connection.execute(
            "INSERT INTO workflows VALUES (?, ?, ?, ?, ?)",
            ("w1", "owner1", "VALIDATED", "test", "test"),
        )

        connection.execute(
            "INSERT INTO workflow_revisions VALUES (?, ?, ?, ?, ?)",
            ("w1", 1, "{}", "a" * 64, "test"),
        )

        connection.execute(
            "INSERT INTO workflow_steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "w1",
                1,
                "step1",
                "provider",
                "PENDING",
                "{}",
                1,
                "operation-key",
                "test",
                "test",
            ),
        )

        yield connection


def insert_consent(db, expires=200, fields='["name"]'):
    db.execute(
        "INSERT INTO consents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "c1",
            "w1",
            1,
            "owner1",
            "digilocker",
            "govbridge",
            "document_review",
            fields,
            100,
            expires,
            None,
        ),
    )


def insert_approval(db, expires=200, step="step1"):
    db.execute(
        "INSERT INTO approvals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "a1",
            "w1",
            1,
            step,
            "owner1",
            "a" * 64,
            "b" * 64,
            "{}",
            100,
            expires,
            None,
            None,
        ),
    )


def test_consent_persistence(db):
    insert_consent(db)

    assert db.execute("SELECT recipient FROM consents").fetchone()[0] == "govbridge"


def test_approval_persistence(db):
    insert_approval(db)

    assert db.execute("SELECT step_id FROM approvals").fetchone()[0] == "step1"


@pytest.mark.parametrize("expires", [99, 100])
def test_invalid_consent_expiry(db, expires):
    with pytest.raises(sqlite3.IntegrityError):
        insert_consent(db, expires=expires)


@pytest.mark.parametrize("expires", [99, 100])
def test_invalid_approval_expiry(db, expires):
    with pytest.raises(sqlite3.IntegrityError):
        insert_approval(db, expires=expires)


@pytest.mark.parametrize("fields", ["[]", "{}", '"name"'])
def test_invalid_consent_fields(db, fields):
    with pytest.raises(sqlite3.IntegrityError):
        insert_consent(db, fields=fields)


def test_missing_step_rejected(db):
    with pytest.raises(sqlite3.IntegrityError):
        insert_approval(db, step="missing")


def test_consent_scope_immutable(db):
    insert_consent(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE consents SET recipient = 'other'")


def test_approval_scope_immutable(db):
    insert_approval(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE approvals SET action_hash = ?",
            ("c" * 64,),
        )


@pytest.mark.parametrize("table", ["consents", "approvals"])
def test_revocation_irreversible(db, table):
    if table == "consents":
        insert_consent(db)
    else:
        insert_approval(db)

    db.execute(f"UPDATE {table} SET revoked_at = 150")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"UPDATE {table} SET revoked_at = NULL")


def test_approval_consumption_irreversible(db):
    insert_approval(db)

    db.execute("UPDATE approvals SET consumed_at = 150")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE approvals SET consumed_at = NULL")


def test_expired_approval_consumption_rejected(db):
    insert_approval(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE approvals SET consumed_at = 200")


def test_revoked_approval_consumption_rejected(db):
    insert_approval(db)

    db.execute("UPDATE approvals SET revoked_at = 120")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE approvals SET consumed_at = 150")


@pytest.mark.parametrize("table", ["consents", "approvals"])
def test_replacement_rejected(db, table):
    if table == "consents":
        insert_consent(db)
    else:
        insert_approval(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"INSERT OR REPLACE INTO {table} SELECT * FROM {table}")


@pytest.mark.parametrize("table", ["consents", "approvals"])
def test_deletion_rejected(db, table):
    if table == "consents":
        insert_consent(db)
    else:
        insert_approval(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"DELETE FROM {table}")
