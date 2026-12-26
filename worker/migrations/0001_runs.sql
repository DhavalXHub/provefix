CREATE TABLE runs (
  id TEXT PRIMARY KEY,
  started_at TEXT NOT NULL,
  summary TEXT NOT NULL
);
CREATE INDEX runs_by_start ON runs (started_at DESC);

-- A record is stored in parts, because one row holds at most 2 MB and one request may use only 10 ms.
CREATE TABLE run_parts (
  run_id TEXT NOT NULL,
  part INTEGER NOT NULL,
  body TEXT NOT NULL,
  PRIMARY KEY (run_id, part)
);
