CREATE TABLE operation_journal(
 id TEXT PRIMARY KEY,
 actor_id INTEGER REFERENCES administrators(id) ON DELETE SET NULL,
 operation_id TEXT NOT NULL,
 operation_kind TEXT NOT NULL CHECK(operation_kind IN ('apply','rollback')),
 target_path TEXT NOT NULL,
 before_content BLOB,
 before_exists INTEGER NOT NULL CHECK(before_exists IN (0,1)),
 before_sha256 TEXT NOT NULL,
 intended_content BLOB,
 intended_exists INTEGER NOT NULL CHECK(intended_exists IN (0,1)),
 intended_sha256 TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('prepared','committed','aborted','recovery_required')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 completed_at TEXT
);
CREATE INDEX operation_journal_state_idx ON operation_journal(state);
