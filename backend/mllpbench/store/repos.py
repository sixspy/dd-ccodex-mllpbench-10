"""仓储层。"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from mllpbench.store.sqlite_store import SqliteStore


class OperatorRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def by_login(self, login: str) -> dict | None:
        return self.store.fetchone("SELECT * FROM operators WHERE login = ?", (login,))


class SessionRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def save(self, token: str, operator_id: int, expires_at: str) -> None:
        self.store.execute(
            "INSERT INTO sessions(token, operator_id, expires_at) VALUES (?,?,?)",
            (token, operator_id, expires_at),
        )

    def get(self, token: str) -> dict | None:
        return self.store.fetchone("SELECT * FROM sessions WHERE token = ?", (token,))

    def delete(self, token: str) -> None:
        self.store.execute("DELETE FROM sessions WHERE token = ?", (token,))


class PatientRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def all_ids(self) -> set[str]:
        rows = self.store.fetchall("SELECT patient_id FROM patients")
        return {str(r["patient_id"]) for r in rows}

    def list(self, limit: int = 100) -> list[dict]:
        return self.store.fetchall("SELECT * FROM patients ORDER BY id LIMIT ?", (limit,))


class MessageRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def insert(self, row: dict) -> int:
        cur = self.store.execute(
            """
            INSERT INTO messages (
                control_id, message_type, payload_text, route_profile,
                status, issues_json, byte_size, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                row["control_id"],
                row["message_type"],
                row["payload_text"],
                row["route_profile"],
                row["status"],
                row.get("issues_json", "[]"),
                row.get("byte_size", 0),
                row["created_at"],
                row["updated_at"],
            ),
        )
        return int(cur.lastrowid)

    def update_status(self, message_id: int, status: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.store.execute(
            "UPDATE messages SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, message_id),
        )

    def list_by_status(self, status: str, limit: int = 50) -> list[dict]:
        return self.store.fetchall(
            "SELECT * FROM messages WHERE status = ? ORDER BY id DESC LIMIT ?",
            (status, limit),
        )

    def by_control_id(self, control_id: str) -> dict | None:
        return self.store.fetchone(
            "SELECT * FROM messages WHERE control_id = ? ORDER BY id DESC LIMIT 1",
            (control_id,),
        )

    def by_control_in_transit(self, control_id: str) -> dict | None:
        """仅匹配「在途」原单，已落地/已拒收/已签收都不算可关联原单。

        孤立 ACK 判定必须走这条查询：不能用 ``by_control_id`` 把历史落地行
        误当在途原单，否则关联面会假绿。
        """
        if not control_id:
            return None
        return self.store.fetchone(
            "SELECT * FROM messages WHERE control_id = ? AND status = ? "
            "ORDER BY id DESC LIMIT 1",
            (control_id, "in_transit"),
        )

    def count_in_transit(self) -> int:
        row = self.store.fetchone(
            "SELECT COUNT(*) AS c FROM messages WHERE status = 'in_transit'"
        )
        return int(row["c"]) if row else 0

    def in_transit_control_ids(self) -> set[str]:
        rows = self.store.fetchall(
            "SELECT DISTINCT control_id FROM messages WHERE status = 'in_transit'"
        )
        return {str(r["control_id"]) for r in rows}

    def ack_rows(self, limit: int = 200) -> list[dict]:
        return self.store.fetchall(
            "SELECT id, control_id, status, route_profile FROM messages "
            "WHERE message_type LIKE 'ACK%' ORDER BY id DESC LIMIT ?",
            (limit,),
        )

    def list_orphan_ack_rows(self, limit: int = 200) -> list[dict]:
        """落地册中不应存在的孤立 ACK 升册行。

        ACK 行的 ``control_id`` 是 MSA-2 关联号；若该号没有在途原单，且不是
        值班重绑写入的行，则视为孤立升册。重绑行由留证廊登记且原单已推进，
        不在此列。
        """
        rows = self.store.fetchall(
            "SELECT id, control_id, status, route_profile, message_type FROM messages "
            "WHERE message_type LIKE 'ACK%' ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        transit = self.in_transit_control_ids()
        rebound = {
            str(r["rebind_control_id"])
            for r in self.store.fetchall(
                "SELECT rebind_control_id FROM orphan_ack_versions "
                "WHERE status = 'rebound'"
            )
        }
        orphans: list[dict] = []
        for row in rows:
            if row.get("route_profile") == "ACK_REBIND":
                continue
            cid = str(row["control_id"])
            if cid in transit or cid in rebound:
                continue
            if row["status"] in ("acked", "nacked"):
                continue
            orphans.append(row)
        return orphans


class QueueStatsRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def snapshot(self) -> dict:
        row = self.store.fetchone("SELECT * FROM queue_stats WHERE id = 1")
        if row is None:
            return {"depth": 0, "soft_limit": 500, "hard_limit": 800}
        return dict(row)

    def bump_depth(self, depth: int) -> None:
        self.store.execute(
            "INSERT INTO queue_stats(id, depth, soft_limit, hard_limit) VALUES (1,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET depth = excluded.depth",
            (depth, 500, 800),
        )


class RejectRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def add(self, control_id: str, reason: str, detail: str = "") -> int:
        now = datetime.now(timezone.utc).isoformat()
        cur = self.store.execute(
            "INSERT INTO reject_corridor(control_id, reason, detail, created_at) VALUES (?,?,?,?)",
            (control_id, reason, detail, now),
        )
        return int(cur.lastrowid)

    def recent(self, limit: int = 40) -> list[dict]:
        return self.store.fetchall(
            "SELECT * FROM reject_corridor ORDER BY id DESC LIMIT ?",
            (limit,),
        )


def dumps_issues(issues: list[str]) -> str:
    return json.dumps(issues, ensure_ascii=False)