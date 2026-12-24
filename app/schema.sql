CREATE TABLE IF NOT EXISTS runs (
    id BIGSERIAL PRIMARY KEY,
    case_id TEXT NOT NULL,
    charge_sheet JSONB NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'complete', 'failed')),
    test_mode BOOLEAN NOT NULL DEFAULT FALSE,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version IN (1, 2)),
    error_summary TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE runs
    ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1
    CHECK (version IN (1, 2));

CREATE TABLE IF NOT EXISTS agent_outputs (
    id BIGSERIAL PRIMARY KEY,
    run_id BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('advocate', 'judge')),
    agent_id TEXT NOT NULL,
    side TEXT CHECK (side IS NULL OR side IN ('defence', 'prosecution')),
    "position" INTEGER NOT NULL CHECK ("position" >= 0),
    status TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    model_used TEXT,
    fallback_used BOOLEAN NOT NULL DEFAULT FALSE,
    output JSONB,
    raw_text TEXT,
    failure_reason TEXT,
    UNIQUE (run_id, agent_id),
    CHECK (status <> 'failed' OR output IS NULL),
    CHECK (status <> 'ok' OR output IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id BIGSERIAL PRIMARY KEY,
    run_id BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    agent_id TEXT NOT NULL,
    attempt INTEGER NOT NULL CHECK (attempt >= 1),
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0 CHECK (prompt_tokens >= 0),
    completion_tokens INTEGER NOT NULL DEFAULT 0 CHECK (completion_tokens >= 0),
    cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
    latency_ms INTEGER NOT NULL DEFAULT 0 CHECK (latency_ms >= 0),
    outcome TEXT NOT NULL CHECK (outcome IN ('ok', 'error', 'invalid_format', 'rate_limited', 'timeout')),
    error_message TEXT,
    raw_text TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
