"""SQLite 访问。

单连接 + 可重入锁：FastAPI 的同步端点会在线程池里并发执行，而 sqlite3
连接本身不是线程安全的。这里用 RLock 串行化访问，并提供 ``transaction()``
上下文把「查在途 → 留证 → 记账」包成一个原子写事务，避免并发投送同一
孤立回执时出现双写。
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class SqliteStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.RLock()
        self._tx_depth = 0

    def connect(self) -> sqlite3.Connection:
        with self._lock:
            if self._conn is None:
                conn = sqlite3.connect(
                    str(self.db_path),
                    timeout=30.0,
                    check_same_thread=False,
                    isolation_level=None,
                )
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
                conn.execute("PRAGMA busy_timeout=30000")
                conn.execute("PRAGMA foreign_keys=ON")
                self._conn = conn
            return self._conn

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self.connect().execute(sql, params)

    def executescript(self, script: str) -> None:
        with self._lock:
            self.connect().executescript(script)

    def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict | None:
        with self._lock:
            row = self.connect().execute(sql, params).fetchone()
            return dict(row) if row else None

    def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict]:
        with self._lock:
            rows = self.connect().execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """原子写事务；锁在事务全程持有，内层 execute 自动并入同一事务。"""
        with self._lock:
            conn = self.connect()
            self._tx_depth += 1
            try:
                if self._tx_depth == 1:
                    conn.execute("BEGIN IMMEDIATE")
                yield conn
                if self._tx_depth == 1:
                    conn.execute("COMMIT")
            except BaseException:
                if self._tx_depth == 1:
                    conn.execute("ROLLBACK")
                raise
            finally:
                self._tx_depth -= 1

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
                self._tx_depth = 0
