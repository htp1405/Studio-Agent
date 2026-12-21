from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.core.config import settings

SCHEMA = Path(__file__).resolve().parent / "schema.sql"

name = conninfo_to_dict(settings.DATABASE_URL)["dbname"]
if input(f"Go '{name}' de xoa va tao lai: ") != name:
    raise SystemExit("Da huy")

# Không thể xóa database đang kết nối, nên vào database 'postgres'
admin_url = make_conninfo(settings.DATABASE_URL, dbname="postgres")
with psycopg.connect(admin_url, autocommit=True) as conn:
    db = sql.Identifier(name)
    conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(db))
    conn.execute(sql.SQL("CREATE DATABASE {}").format(db))

with psycopg.connect(settings.DATABASE_URL) as conn:
    conn.execute(SCHEMA.read_text(encoding="utf-8-sig"))

print("Da tao lai database")