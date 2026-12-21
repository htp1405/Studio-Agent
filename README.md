<!-- # Agent Studio

Backend API for managing projects, AI agents, and workflows. The `frontend` directory is currently empty, so this repository does not yet include a user interface.

## Requirements

- Python 3.10 or newer
- PostgreSQL with permission to create the `pgcrypto` extension

## Run locally (Windows PowerShell)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `backend/.env`, then create the database tables by running `backend/app/database/schema.sql` against that database. Start the API from the `backend` directory:

```powershell
uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`; interactive API documentation is at `/docs`, and the database health check is at `/health`.

## Main routes

- `POST /api/v1/projects`, `GET /api/v1/projects`, `GET /api/v1/projects/{project_id}`, `PATCH /api/v1/projects/{project_id}`, `DELETE /api/v1/projects/{project_id}`
- `POST /api/v1/agents/projects/{project_id}`, `GET /api/v1/agents/projects/{project_id}`, `GET /api/v1/agents/{agent_id}`, `PUT /api/v1/agents/{agent_id}`, `DELETE /api/v1/agents/{agent_id}`
- `POST /api/v1/workflows/projects/{project_id}`, `GET /api/v1/workflows/projects/{project_id}`, `GET /api/v1/workflows/{workflow_id}`, `PATCH /api/v1/workflows/{workflow_id}`, `DELETE /api/v1/workflows/{workflow_id}`

Workflow run execution, approval decisions, authentication, and the frontend have not been implemented yet. -->
# Agent Studio

Backend API for building multi-agent AI workflows with human-in-the-loop approval.
Each workflow is an ordered list of steps; each step is run by an agent powered by
Google Gemini. A step can require human approval before the workflow continues.

## Tech stack

FastAPI, PostgreSQL (psycopg 3 + connection pool), Pydantic v2, Google Gemini API, pytest.

## How a run works

1. `POST /api/v1/workflows/{id}/run` creates a run and returns `202` with a `run_id`.
2. Steps run in the background in `step_order`. Each step receives the original input
   and the previous step's output, and its result is saved to the database immediately.
3. If a step has `requires_approval`, the run pauses as `waiting_for_approval` and an
   approval request is created.
4. `POST /api/v1/approvals/{id}/decide`: `approved` resumes the remaining steps,
   `rejected` cancels the run.
5. Clients poll `GET /api/v1/runs/{run_id}` for status and per-step output.

Run statuses: `running`, `waiting_for_approval`, `completed`, `failed`, `cancelled`.

## Requirements

- Python 3.10+
- PostgreSQL with permission to create the `pgcrypto` extension
- A Gemini API key

## Run locally (Windows PowerShell)

    cd backend
    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements-dev.txt
    Copy-Item .env.example .env

Set `DATABASE_URL` and `GEMINI_API_KEY` in `backend/.env`, then run
`backend/app/database/schema.sql` against your database. Start the API:

    uvicorn app.main:app --reload

API docs: `http://localhost:8000/docs`. Health check: `/health`.

## Tests

    pytest -v

Tests use the real database but replace Gemini with a fake, so they cost nothing and
are deterministic. Use a separate database via `TEST_DATABASE_URL`.

## Main routes (prefix `/api/v1`)

| Area | Routes |
|---|---|
| Projects | `POST/GET /projects`, `GET/PATCH/DELETE /projects/{id}` |
| Agents | `POST/GET /agents/projects/{project_id}`, `GET/PUT/DELETE /agents/{id}` |
| Workflows | `POST/GET /workflows/projects/{project_id}`, `GET/PATCH/DELETE /workflows/{id}` |
| Steps | `POST/GET /workflows/{id}/steps`, `PATCH/DELETE /steps/{step_id}` |
| Runs | `POST /workflows/{id}/run`, `GET /workflows/{id}/runs`, `GET /runs/{run_id}` |
| Approvals | `GET /approvals`, `POST /approvals/{id}/decide` |

## Limitations

- Background execution uses FastAPI `BackgroundTasks`: a run in progress is lost if the
  server restarts (such runs are marked `failed` on the next startup).
- No authentication yet. The `frontend` directory is empty.