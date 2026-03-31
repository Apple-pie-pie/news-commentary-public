CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bucket_type TEXT,
  source_name TEXT,
  source_doc_id TEXT,
  source_url TEXT,
  title_original TEXT,
  title_zh_cn TEXT,
  language_code TEXT,
  publish_time TEXT,
  fetch_time TEXT,
  analysis_text_zh TEXT,
  cluster_id TEXT,
  is_representative INTEGER,
  importance_score REAL,
  sentiment_score REAL,
  status TEXT,
  raw_object_key TEXT,
  cache_expire_at TEXT,
  normalized_text_hash TEXT
);

CREATE TABLE IF NOT EXISTS document_bodies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  document_id INTEGER UNIQUE,
  body_original TEXT,
  body_zh_cn TEXT,
  body_preview TEXT,
  is_persisted INTEGER,
  storage_mode TEXT
);

CREATE TABLE IF NOT EXISTS clusters (
  cluster_id TEXT PRIMARY KEY,
  bucket_type TEXT,
  representative_document_id INTEGER,
  cluster_size INTEGER,
  digest_text TEXT,
  importance_score REAL,
  sentiment_score REAL,
  rank_score REAL
);

CREATE TABLE IF NOT EXISTS cluster_members (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cluster_id TEXT,
  document_id INTEGER,
  member_order INTEGER
);

CREATE TABLE IF NOT EXISTS report_runs (
  run_id TEXT PRIMARY KEY,
  window_start TEXT,
  window_end TEXT,
  started_at TEXT,
  finished_at TEXT,
  status TEXT
);

CREATE TABLE IF NOT EXISTS report_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT,
  bucket_type TEXT,
  cluster_id TEXT,
  display_title TEXT,
  display_summary TEXT,
  display_order INTEGER
);

CREATE TABLE IF NOT EXISTS mail_targets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE,
  enabled INTEGER,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS sync_state (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_name TEXT,
  state_key TEXT,
  state_value TEXT,
  updated_at TEXT
);
