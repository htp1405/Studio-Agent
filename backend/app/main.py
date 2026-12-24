from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.health import router as health_router
from app.database.connection import create_connection_pool

from app.api.v1.projects import router as projects_router
from app.api.v1.workflows import router as workflows_router
from app.api.v1.agents import router as agents_router
from app.api.v1.agent_run import router as agent_run_router
from app.api.v1.workflow_runs import router as workflow_run_router
from app.api.v1.workflow_steps import router as workflow_steps_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.runs import router as runs_router
from app.api.v1.tools import router as tools_router


# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     if not settings.DATABASE_URL.strip():
#         raise RuntimeError("DATABASE_URL is required. Set it in backend/.env before starting the API.")

#     pool = create_connection_pool()
#     app.state.pool = pool
#     try:
#         yield
#     finally:
#         pool.close()

from app.services.workflow_executor import recover_orphaned_runs

@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.DATABASE_URL.strip():
        raise RuntimeError("DATABASE_URL is required. Set it in backend/.env before starting the API.")

    pool = create_connection_pool()
    app.state.pool = pool

    fixed = recover_orphaned_runs(pool)
    if fixed:
        print(f"Đã đánh dấu failed {fixed} run bị treo từ lần chạy trước")

    try:
        yield
    finally:
        pool.close()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Multi-Agent AI Video Production Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



app.include_router(workflow_steps_router, prefix="/api/v1")
app.include_router(health_router)
app.include_router(projects_router, prefix="/api/v1")
app.include_router(agents_router, prefix="/api/v1")
app.include_router(workflows_router, prefix="/api/v1")
app.include_router(agent_run_router, prefix="/api/v1")
app.include_router(workflow_run_router, prefix="/api/v1")
app.include_router(approvals_router, prefix="/api/v1")
app.include_router(runs_router, prefix="/api/v1")


app.include_router(tools_router, prefix="/api/v1")

@app.get("/")
def root():
    return {
        "message": "Welcome to Agent Studio API",
        "status": "running",
    }
