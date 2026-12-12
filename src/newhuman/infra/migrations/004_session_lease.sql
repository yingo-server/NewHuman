CREATE TABLE IF NOT EXISTS session_leases (
  bot_id TEXT NOT NULL,
  session_id TEXT NOT NULL,
  owner TEXT NOT NULL,
  expires_at INTEGER NOT NULL,
  PRIMARY KEY (bot_id, session_id)
);
CREATE INDEX IF NOT EXISTS idx_leases_expiry ON session_leases(expires_at);
