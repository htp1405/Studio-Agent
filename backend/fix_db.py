import psycopg

from app.core.config import settings

with psycopg.connect(settings.DATABASE_URL) as conn:
    # Thêm cột còn thiếu, dữ liệu cũ được giữ nguyên
    conn.execute(
        """
        ALTER TABLE agents
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        """
    )

    # Xóa project "Test" còn sót từ lần chạy bị lỗi (agent của nó bị xóa theo)
    conn.execute(
        "DELETE FROM projects WHERE id = %s",
        ("f76f8347-5851-4b84-9ecf-30949a721b0a",),
    )

print("Da sua xong")