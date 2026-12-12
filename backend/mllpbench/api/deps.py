"""依赖注入。"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Header, HTTPException

from mllpbench import settings
from mllpbench.security.auth import AuthService
from mllpbench.store.bootstrap import bootstrap_store
from mllpbench.store.sqlite_store import SqliteStore


@lru_cache(maxsize=1)
def get_store() -> SqliteStore:
    # 读模块属性而非导入期常量，便于测试/多实例切换库路径。
    store = SqliteStore(settings.MLLPBENCH_DB)
    bootstrap_store(store, settings.MLLPBENCH_FIXTURES)
    return store


def get_auth() -> AuthService:
    return AuthService(get_store())


def require_user(authorization: str | None = Header(default=None)) -> dict:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    user = get_auth().resolve(token)
    if user is None:
        raise HTTPException(status_code=401, detail="未登录或会话失效")
    return user