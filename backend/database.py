"""Database configuration and connection utilities for local PostgreSQL and Neon."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

import psycopg
from psycopg.rows import dict_row

MIGRATION_PATH = Path(__file__).resolve().parent / "migrations" / "init.sql"
_schema_initialized = False


def get_database_url() -> Optional[str]:
    """Return DATABASE_URL from environment, or None if not configured."""
    url = os.getenv("DATABASE_URL", "").strip()
    return url or None


@contextmanager
def get_connection(connect_timeout: int = 8) -> Iterator[psycopg.Connection]:
    """Yield a psycopg connection using dict_row. Caller manages transactions."""
    database_url = get_database_url()
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")

    connect_kwargs: dict[str, object] = {
        "row_factory": dict_row,
        "connect_timeout": connect_timeout,
    }
    if ".neon.tech" in database_url and "sslmode=" not in database_url:
        connect_kwargs["sslmode"] = "require"

    conn = psycopg.connect(database_url, **connect_kwargs)
    try:
        yield conn
    finally:
        conn.close()


def check_db_health(connect_timeout: int = 5) -> tuple[bool, str]:
    """Check whether PostgreSQL is reachable without raising unhandled exceptions."""
    if not get_database_url():
        return False, "not_configured"
    try:
        with get_connection(connect_timeout=connect_timeout) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                cur.fetchone()
        return True, "connected"
    except Exception:
        return False, "unreachable"


def init_schema(connect_timeout: int = 10) -> None:
    """Apply initial schema idempotently when PostgreSQL is reachable."""
    global _schema_initialized
    if not get_database_url() or not MIGRATION_PATH.exists():
        return
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    with get_connection(connect_timeout=connect_timeout) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()
    _schema_initialized = True


def ensure_schema_initialized() -> None:
    """Lazily initialize schema once per process when DB becomes reachable (handles Neon cold starts)."""
    if _schema_initialized or not get_database_url():
        return
    try:
        init_schema()
    except Exception:
        pass
