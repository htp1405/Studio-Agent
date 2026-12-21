from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg import Connection
from psycopg.rows import dict_row

from app.database.connection import get_db
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["Projects"])

ALLOWED_PROJECT_UPDATE_FIELDS = frozenset({"name", "description", "status"})


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(data: ProjectCreate, conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO projects (name, description)
            VALUES (%s, %s)
            RETURNING *
            """,
            (data.name, data.description),
        )
        return cur.fetchone()


@router.get("", response_model=list[ProjectResponse])
def get_projects(conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT *
            FROM projects
            ORDER BY created_at DESC
            """
        )
        return cur.fetchall()


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM projects WHERE id = %s", (project_id,))
        project = cur.fetchone()

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    return project


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: UUID,
    data: ProjectUpdate,
    conn: Connection = Depends(get_db),
):
    changes = {
        key: value
        for key, value in data.model_dump(exclude_unset=True).items()
        if key in ALLOWED_PROJECT_UPDATE_FIELDS
    }
    if not changes:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided",
        )
    for field in ("name", "status"):
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be null",
            )

    assignments = ", ".join(f"{column} = %s" for column in changes)
    values = list(changes.values()) + [project_id]

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"UPDATE projects SET {assignments}, updated_at = NOW() WHERE id = %s RETURNING *",
            values,
        )
        project = cur.fetchone()

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM projects WHERE id = %s RETURNING id",
            (project_id,),
        )
        deleted = cur.fetchone()

    if deleted is None:
        raise HTTPException(status_code=404, detail="Project not found")

    return None
