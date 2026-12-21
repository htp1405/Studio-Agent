from collections.abc import Generator

from fastapi import Request
from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.core.config import settings


def create_connection_pool() -> ConnectionPool:
    pool = ConnectionPool(
        conninfo=settings.DATABASE_URL,
        min_size=1,
        max_size=10,
        kwargs={"autocommit": True},
        open= True
    )
    pool.wait()
    return pool

def get_db(request: Request) -> Generator[Connection, None, None]:
    pool: ConnectionPool | None = getattr(request.app.state, "pool", None)
    if pool is None:
        raise RuntimeError("Database connection pool is not initialized")

    with pool.connection() as conn:
        yield conn
