BEGIN;

CREATE TABLE IF NOT EXISTS app_users (
    id UUID PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (email = LOWER(email))
);

CREATE TABLE IF NOT EXISTS user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS user_sessions_expiry_idx
    ON user_sessions (expires_at);

CREATE TABLE IF NOT EXISTS uploads (
    upload_id TEXT PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES app_users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE reviews
    ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES app_users(id);

CREATE INDEX IF NOT EXISTS reviews_user_created_idx
    ON reviews (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS review_requests (
    job_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES app_users(id),
    upload_id TEXT NOT NULL REFERENCES uploads(upload_id),
    mode TEXT NOT NULL CHECK (mode IN ('mock', 'gemini')),
    status TEXT NOT NULL DEFAULT 'reserved'
        CHECK (status IN ('reserved', 'queued', 'finished', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS review_requests_user_created_idx
    ON review_requests (user_id, created_at DESC);

COMMIT;
