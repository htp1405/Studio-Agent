from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.database.connection import get_db
from app.schemas.agent import AgentCreate, AgentResponse, AgentUpdate

router = APIRouter(prefix="/agents", tags=["Agents"])


@router.post(
    "/projects/{project_id}",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_agent(
    project_id: UUID,
    data: AgentCreate,
    conn: Connection = Depends(get_db),
):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM projects WHERE id = %s", (project_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Project not found")

        cur.execute(
            """
            INSERT INTO agents (
                project_id,
                name,
                role,
                model,
                system_prompt,
                config
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                project_id,
                data.name,
                data.role,
                data.model,
                data.system_prompt,
                Jsonb(data.config),
            ),
        )
        return cur.fetchone()


@router.get("/projects/{project_id}", response_model=list[AgentResponse])
def get_project_agents(
    project_id: UUID,
    conn: Connection = Depends(get_db),
):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM projects WHERE id = %s", (project_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Project not found")

        cur.execute(
            """
            SELECT *
            FROM agents
            WHERE project_id = %s
            ORDER BY created_at DESC
            """,
            (project_id,),
        )
        return cur.fetchall()


@router.get("/{agent_id}", response_model=AgentResponse)
def get_agent(agent_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM agents WHERE id = %s", (agent_id,))
        agent = cur.fetchone()

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    return agent


@router.put("/{agent_id}", response_model=AgentResponse)
def update_agent(
    agent_id: UUID,
    data: AgentUpdate,
    conn: Connection = Depends(get_db),
):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE agents
            SET
                name = %s,
                role = %s,
                model = %s,
                system_prompt = %s,
                config = %s,
                updated_at = NOW()
            WHERE id = %s
            RETURNING *
            """,
            (
                data.name,
                data.role,
                data.model,
                data.system_prompt,
                Jsonb(data.config),
                agent_id,
            ),
        )
        agent = cur.fetchone()

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    return agent


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: UUID, conn: Connection = Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM agents WHERE id = %s RETURNING id",
            (agent_id,),
        )
        deleted = cur.fetchone()

    if deleted is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    return None