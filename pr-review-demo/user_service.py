"""Existing user service module (baseline repo code before the PR)."""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

logger = logging.getLogger(__name__)


def get_user_by_id(conn: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
    """Fetch a single user record safely using a parameterized query."""
    cursor = conn.execute(
        "SELECT id, email, role FROM users WHERE id = ?",
        (user_id,),
    )
    row = cursor.fetchone()
    if row is None:
        logger.info("User lookup missed for user_id=%s", user_id)
        return None
    return {"id": row[0], "email": row[1], "role": row[2]}
