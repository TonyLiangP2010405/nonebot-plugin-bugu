"""保存发布凭证、绑定和订阅偏好。每个机器人和 QQ 用户有独立的空间。"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4


class StarlightState:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _query(self, sql: str, *args):
        with closing(self._connect()) as db, db:
            return db.execute(sql, args).fetchall()

    def _connect(self) -> sqlite3.Connection:
        # 站点的发布凭证可用来撤回内容，文件只需由机器人运行用户读取。
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch(mode=0o600, exist_ok=True)
        db = sqlite3.connect(self.path)
        try:
            db.execute(
                "CREATE TABLE IF NOT EXISTS state ("
                "account TEXT, key TEXT, value TEXT, PRIMARY KEY (account, key))"
            )
        except Exception:
            db.close()
            raise
        return db

    async def get(self, account: str, key: str, default=None):
        rows = await asyncio.to_thread(
            self._query, "SELECT value FROM state WHERE account = ? AND key = ?", account, key
        )
        return json.loads(rows[0][0]) if rows else default

    async def set(self, account: str, key: str, value) -> None:
        await asyncio.to_thread(
            self._query,
            "INSERT OR REPLACE INTO state VALUES (?, ?, ?)",
            account,
            key,
            json.dumps(value, ensure_ascii=False),
        )

    def _save_many(self, account: str, values: dict) -> None:
        with closing(self._connect()) as db, db:
            db.executemany(
                "INSERT OR REPLACE INTO state VALUES (?, ?, ?)",
                (
                    (account, key, json.dumps(value, ensure_ascii=False))
                    for key, value in values.items()
                ),
            )

    async def save_many(self, account: str, values: dict) -> None:
        if values:
            await asyncio.to_thread(self._save_many, account, values)

    async def delete(self, account: str, key: str) -> None:
        await asyncio.to_thread(
            self._query, "DELETE FROM state WHERE account = ? AND key = ?", account, key
        )

    async def token(self, account: str) -> str:
        token = await self.get(account, "token")
        if token:
            return token
        await asyncio.to_thread(
            self._query,
            "INSERT OR IGNORE INTO state VALUES (?, 'token', ?)",
            account,
            json.dumps(str(uuid4())),
        )
        return await self.get(account, "token")

    async def publications(self, account: str) -> list:
        rows = await asyncio.to_thread(
            self._query,
            "SELECT value FROM state WHERE account = ? AND key LIKE 'post:%' ORDER BY rowid DESC",
            account,
        )
        return [json.loads(value) for (value,) in rows]

    async def push_accounts(self) -> list[str]:
        rows = await asyncio.to_thread(
            self._query, "SELECT account FROM state WHERE key = 'push' AND value = 'true'"
        )
        return [account for (account,) in rows]
