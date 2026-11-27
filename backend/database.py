"""Database configuration and connection utilities for local PostgreSQL and Neon."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

import psycopg
from psycopg.rows import dict_row

MIGRATION_PATH = Path(__file__).resolve().parent / "migrations" / "init.sql"


def get_database_url() -> Optional[str]:
    """Return DATABASE_URL from environment, or None if not configured."""
    url = os.getenv("DATABASE_URL", "").strip()
    return url or None


@contextmanager
def get_connection(connect_timeout: int = 3) -> Iterator[psycopg.Connection]:
    """Yield a psycopg connection using dict_row. Caller manages transactions."""
    database_url = get_database_url()
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")

    conn = psycopg.connect(
        database_url,
        row_factory=dict_row,
        connect_timeout=connect_timeout,
    )
    try:
        yield conn
    finally:
        conn.close()


def check_db_health() -> tuple[bool, str]:
    """Check whether PostgreSQL is reachable without raising unhandled exceptions."""
    if not get_database_url():
        return False, "not_configured"
    try:
        with get_connection(connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                cur.fetchone()
        return True, "connected"
    except Exception:
        return False, "unreachable"


def init_schema() -> None:
    """Apply initial schema idempotently when PostgreSQL is reachable."""
    if not get_database_url() or not MIGRATION_PATH.exists():
        return
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    with get_connection(connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()
