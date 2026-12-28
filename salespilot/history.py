"""Revision-history helpers.

The caller owns the transaction. That lets an order, its invoice, the stock
changes, and the history entry either all commit or all roll back together.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone


def utc_now_iso() -> str:
    """Return a timezone-aware UTC timestamp in ISO 8601 format."""

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_revision(
    connection: sqlite3.Connection,
    *,
    entity_type: str,
    entity_id: str | int,
    action: str,
    details: str,
    created_at: str | None = None,
) -> int:
    """Record one change and return the new history row id."""

    cursor = connection.execute(
        """
        INSERT INTO revision_history
            (entity_type, entity_id, action, details, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (entity_type, str(entity_id), action, details, created_at or utc_now_iso()),
    )
    return int(cursor.lastrowid)


def list_revisions(
    connection: sqlite3.Connection,
    *,
    entity_type: str,
    entity_id: str | int,
) -> list[sqlite3.Row]:
    """Return the history for one entity in chronological order."""

    return connection.execute(
        """
        SELECT id, entity_type, entity_id, action, details, created_at
        FROM revision_history
        WHERE entity_type = ? AND entity_id = ?
        ORDER BY id
        """,
        (entity_type, str(entity_id)),
    ).fetchall()
