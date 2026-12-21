import psycopg
from psycopg.types.json import Jsonb

from app.core.config import settings

with psycopg.connect(settings.DATABASE_URL) as conn:
    # 1. Bảng agents đang có những cột nào?
    rows = conn.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = 'agents'
        ORDER BY ordinal_position
        """
    ).fetchall()
    print("Cot cua bang agents:", [r[0] for r in rows])

    # 2. Thử insert giống API, xong hủy (không lưu dữ liệu)
    try:
        with conn.transaction(force_rollback=True):
            pid = conn.execute(
                "INSERT INTO projects (name) VALUES ('check') RETURNING id"
            ).fetchone()[0]
            conn.execute(
                """
                INSERT INTO agents (project_id, name, role, model, system_prompt, config)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (pid, "Writer", "writer", None, None, Jsonb({})),
            )
        print("Insert agent OK")
    except psycopg.Error as e:
        print("LOI:", type(e).__name__, e)