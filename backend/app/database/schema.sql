-- =========================================
-- EXTENSIONS
-- =========================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;


-- =========================================
-- 1. PROJECTS
-- =========================================

CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    name VARCHAR(255) NOT NULL,
    description TEXT,

    status VARCHAR(30) NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'archived')),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- =========================================
-- 2. AGENTS
-- =========================================

CREATE TABLE IF NOT EXISTS agents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    project_id UUID NOT NULL
        REFERENCES projects(id)
        ON DELETE CASCADE,

    name VARCHAR(255) NOT NULL,
    role VARCHAR(100) NOT NULL,
    model VARCHAR(100),

    system_prompt TEXT,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- =========================================
-- 3. WORKFLOWS
-- =========================================

CREATE TABLE IF NOT EXISTS workflows (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    project_id UUID NOT NULL
        REFERENCES projects(id)
        ON DELETE CASCADE,

    name VARCHAR(255) NOT NULL,
    description TEXT,

    graph_config JSONB NOT NULL DEFAULT '{}'::jsonb,

    status VARCHAR(30) NOT NULL DEFAULT 'draft'
        CHECK (
            status IN ('draft', 'active', 'archived')
        ),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- =========================================
-- 4. WORKFLOW STEPS
-- Mỗi dòng = 1 bước của workflow: agent nào chạy, thứ tự bao nhiêu,
-- và instruction (nhiệm vụ riêng của bước đó).
-- Xóa workflow hoặc agent thì các step liên quan bị xóa theo (CASCADE),
-- nên xóa project không còn bị lỗi khóa ngoại.
-- =========================================

CREATE TABLE IF NOT EXISTS workflow_steps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    workflow_id UUID NOT NULL
        REFERENCES workflows(id)
        ON DELETE CASCADE,

    agent_id UUID NOT NULL
        REFERENCES agents(id)
        ON DELETE CASCADE,

    step_order INTEGER NOT NULL CHECK (step_order > 0),
    instruction TEXT NOT NULL,
    requires_approval BOOLEAN NOT NULL DEFAULT FALSE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (workflow_id, step_order)
);


-- =========================================
-- 5. WORKFLOW RUNS
-- =========================================

CREATE TABLE IF NOT EXISTS workflow_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    workflow_id UUID NOT NULL
        REFERENCES workflows(id)
        ON DELETE CASCADE,

    status VARCHAR(30) NOT NULL DEFAULT 'pending'
        CHECK (
            status IN (
                'pending',
                'running',
                'waiting_for_approval',
                'completed',
                'failed',
                'cancelled'
            )
        ),

    input_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    output_data JSONB,

    error_message TEXT,

    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- =========================================
-- 6. APPROVAL REQUESTS
-- =========================================

CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    workflow_run_id UUID NOT NULL
        REFERENCES workflow_runs(id)
        ON DELETE CASCADE,

    stage VARCHAR(100) NOT NULL,

    status VARCHAR(30) NOT NULL DEFAULT 'pending'
        CHECK (
            status IN ('pending', 'approved', 'rejected')
        ),

    payload JSONB DEFAULT '{}'::jsonb,

    decision_note TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);


-- =========================================
-- 7. INDEXES
-- =========================================

-- Agents
CREATE INDEX IF NOT EXISTS idx_agents_project_id
ON agents(project_id);

-- Workflows
CREATE INDEX IF NOT EXISTS idx_workflows_project_id
ON workflows(project_id);

-- Workflow Steps
-- (workflow_id đã có index nhờ UNIQUE (workflow_id, step_order))
CREATE INDEX IF NOT EXISTS idx_workflow_steps_agent_id
ON workflow_steps(agent_id);

-- Workflow Runs
CREATE INDEX IF NOT EXISTS idx_workflow_runs_workflow_id
ON workflow_runs(workflow_id);

-- Approval Requests
CREATE INDEX IF NOT EXISTS idx_approval_requests_workflow_run_id
ON approval_requests(workflow_run_id);

CREATE INDEX IF NOT EXISTS idx_approval_requests_status
ON approval_requests(status);