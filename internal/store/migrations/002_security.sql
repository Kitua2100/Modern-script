ALTER TABLE administrators ADD COLUMN mfa_enabled INTEGER NOT NULL DEFAULT 0 CHECK(mfa_enabled IN (0,1));
ALTER TABLE administrators ADD COLUMN mfa_secret BLOB;
ALTER TABLE administrators ADD COLUMN mfa_pending_secret BLOB;
CREATE TABLE password_recovery_codes(id INTEGER PRIMARY KEY AUTOINCREMENT,administrator_id INTEGER NOT NULL REFERENCES administrators(id) ON DELETE CASCADE,code_hash TEXT NOT NULL,used_at TEXT,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX recovery_codes_admin_idx ON password_recovery_codes(administrator_id);
