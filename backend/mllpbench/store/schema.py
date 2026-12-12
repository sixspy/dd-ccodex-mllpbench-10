"""建表语句。"""

from __future__ import annotations

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'operator'
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    operator_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (operator_id) REFERENCES operators(id)
);

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    ward TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    control_id TEXT NOT NULL,
    message_type TEXT NOT NULL,
    payload_text TEXT NOT NULL,
    route_profile TEXT NOT NULL,
    status TEXT NOT NULL,
    issues_json TEXT NOT NULL DEFAULT '[]',
    byte_size INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_control ON messages(control_id);
CREATE INDEX IF NOT EXISTS idx_messages_status ON messages(status);

CREATE TABLE IF NOT EXISTS reject_corridor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    control_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS archive_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    control_id TEXT NOT NULL,
    message_type TEXT NOT NULL,
    payload_text TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    archived_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS queue_stats (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    depth INTEGER NOT NULL DEFAULT 0,
    soft_limit INTEGER NOT NULL DEFAULT 500,
    hard_limit INTEGER NOT NULL DEFAULT 800
);

-- 孤立应答留证廊：无在途原单的 ACK 原始字节独立版本。
-- version=1 为原始孤立帧，写入后永久冻结，不得改写或删除。
-- version>=2 为值班核对后派生重绑的版本帧，原版本保持不变。
CREATE TABLE IF NOT EXISTS orphan_ack_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER,
    version INTEGER NOT NULL,
    dedupe_key TEXT NOT NULL UNIQUE,
    fingerprint TEXT NOT NULL,
    control_id TEXT NOT NULL DEFAULT '',
    message_type TEXT NOT NULL DEFAULT 'ACK',
    payload_text TEXT NOT NULL,
    raw_bytes_b64 TEXT NOT NULL DEFAULT '',
    ack_code TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'frozen',
    rebind_control_id TEXT NOT NULL DEFAULT '',
    rebound_message_id INTEGER,
    issues_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orphan_fingerprint ON orphan_ack_versions(fingerprint);
CREATE INDEX IF NOT EXISTS idx_orphan_source ON orphan_ack_versions(source_id);
CREATE INDEX IF NOT EXISTS idx_orphan_status ON orphan_ack_versions(status);

CREATE TABLE IF NOT EXISTS counters (
    key TEXT PRIMARY KEY,
    value INTEGER NOT NULL DEFAULT 0
);
"""
