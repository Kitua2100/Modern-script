ALTER TABLE administrators ADD COLUMN mfa_last_step INTEGER NOT NULL DEFAULT -1;
CREATE TABLE login_rate_limits(bucket_key TEXT PRIMARY KEY,window_started INTEGER NOT NULL,attempts INTEGER NOT NULL,blocked_until INTEGER NOT NULL DEFAULT 0,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX login_rate_limits_updated_idx ON login_rate_limits(updated_at);
