CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  stage TEXT NOT NULL,
  progress INTEGER NOT NULL DEFAULT 0,
  message TEXT NOT NULL,
  level TEXT NOT NULL DEFAULT 'info',
  source_name TEXT NOT NULL DEFAULT 'main.py',
  exe_name TEXT NOT NULL DEFAULT 'app',
  ip TEXT NOT NULL DEFAULT 'unknown',
  created_at REAL NOT NULL,
  started_at REAL,
  finished_at REAL,
  expires_at REAL,
  error_json TEXT,
  result_json TEXT,
  release_tag TEXT,
  seq INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at);
CREATE INDEX IF NOT EXISTS idx_jobs_ip ON jobs(ip, created_at);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);

CREATE TABLE IF NOT EXISTS events (
  job_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  type TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at REAL NOT NULL,
  PRIMARY KEY (job_id, seq)
);
