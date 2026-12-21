import logging

from fastapi import APIRouter, Depends, HTTPException
from psycopg import Connection

from app.core.config import settings
from app.database.connection import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
def check_health(conn: Connection = Depends(get_db)):
    try:
        conn.execute("SELECT 1").fetchone()
        return {
            "status": "online",
            "application": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "database": "connected",
        }
    except Exception:
        logger.exception("Database health check failed")
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        )
