from pathlib import Path

import psycopg

from app.core.config import settings

SCHEMA = Path(__file__).resolve().parent / "app" / "database" / "schema.sql"

with psycopg.connect(settings.DATABASE_URL) as conn:
    conn.execute(SCHEMA.read_text(encoding="utf-8-sig"))

    # In cột của từng bảng để kiểm tra
    rows = conn.execute(
        """
        SELECT table_name, string_agg(column_name, ', ' ORDER BY ordinal_position)
        FROM information_schema.columns
        WHERE table_schema = current_schema()
        GROUP BY table_name
        ORDER BY table_name
        """
    ).fetchall()

    for table, columns in rows:
        print(f"{table}: {columns}")

    # Xóa project test còn sót từ lần chạy bị lỗi
    conn.execute(
        "DELETE FROM projects WHERE id = %s",
        ("135b7d4c-d2c7-48d6-9e0e-3766956abf94",),
    )