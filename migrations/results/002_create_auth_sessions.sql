CREATE TABLE auth_sessions (
    token_hash text PRIMARY KEY,
    profile jsonb NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE INDEX auth_sessions_expires_at_idx ON auth_sessions (expires_at);
