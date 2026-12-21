import psycopg
from psycopg.types.json import Jsonb

from app.core.config import settings

COLUMNS_SQL = """
    SELECT column_name FROM information_schema.columns
    WHERE table_schema = current_schema() AND table_name = 'workflows'
    ORDER BY ordinal_position
"""

with psycopg.connect(settings.DATABASE_URL, autocommit=True) as conn:
    print("Truoc:", [r[0] for r in conn.execute(COLUMNS_SQL)])

    # Cột nào đã có thì được bỏ qua
    conn.execute(
        """
        ALTER TABLE workflows
        ADD COLUMN IF NOT EXISTS description TEXT,
        ADD COLUMN IF NOT EXISTS graph_config JSONB NOT NULL DEFAULT '{}'::jsonb,
        ADD COLUMN IF NOT EXISTS status VARCHAR(30) NOT NULL DEFAULT 'draft',
        ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        """
    )

    print("Sau  :", [r[0] for r in conn.execute(COLUMNS_SQL)])

    # Xóa project test còn sót
    conn.execute(
        "DELETE FROM projects WHERE id = %s",
        ("135b7d4c-d2c7-48d6-9e0e-3766956abf94",),
    )

    # Thử insert giống API, xong hủy
    try:
        with conn.transaction(force_rollback=True):
            pid = conn.execute(
                "INSERT INTO projects (name) VALUES ('check') RETURNING id"
            ).fetchone()[0]
            conn.execute(
                """
                INSERT INTO workflows (project_id, name, description, graph_config, status)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (pid, "Flow", None, Jsonb({}), "draft"),
            )
        print("Insert workflow OK")
    except psycopg.Error as e:
        print("LOI:", type(e).__name__, e)