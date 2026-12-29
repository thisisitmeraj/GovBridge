"""Database dependency and safe exception mapping for the local workflow API."""

import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from fastapi import HTTPException

from .persistence.database import connect_database
from .persistence.migration import migrate
from .persistence.repository import WorkflowNotFound
from .persistence.transitions import AuthorizationRequired, StaleState


def get_db() -> Iterator[sqlite3.Connection]:
    configured = os.environ.get("GOVBRIDGE_DB_PATH")
    with connect_database(Path(configured) if configured else None) as db:
        migrate(db)
        yield db


def api_error(exc: Exception) -> HTTPException:
    if isinstance(exc, WorkflowNotFound):
        return HTTPException(404, "Resource not found")
    if isinstance(exc, AuthorizationRequired):
        return HTTPException(403, "Action is not authorized")
    if isinstance(exc, (StaleState, sqlite3.IntegrityError)):
        return HTTPException(409, "Workflow state changed")
    if isinstance(exc, ValueError):
        return HTTPException(422, "Invalid workflow request")
    return HTTPException(500, "Workflow request failed")
