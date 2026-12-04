"""收集进度（本地）。

站点自己的「我已获得 / 我已解锁」进度要邮箱 + 密码登录才能同步。
在 bot 里保存用户的站点密码是不合适的，所以这里做一份**本机进度**：
按 QQ 号分开，存在 localstore 的 data 目录里，和站点账号互不影响。

进度分三类：

* ``starsea`` —— 星海物种，key 是物种 id
* ``flower``  —— 鲜花，key 是花名
* ``recipe``  —— 菜谱，key 是菜谱编号
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Dict, Optional, Set

from nonebot.log import logger

KIND_STARSEA = "starsea"
KIND_FLOWER = "flower"
KIND_RECIPE = "recipe"
KINDS = (KIND_STARSEA, KIND_FLOWER, KIND_RECIPE)

KIND_LABELS = {
    KIND_STARSEA: "星海物种",
    KIND_FLOWER: "鲜花",
    KIND_RECIPE: "菜谱",
}


class CollectionStore:
    """按用户保存的收集进度，进程内缓存 + 原子落盘。"""

    def __init__(self, path: Optional[Path]) -> None:
        self.path = Path(path) if path is not None else None
        self._data: Dict[str, Dict[str, Set[str]]] = {}
        self._loaded = False
        self._lock: Optional[asyncio.Lock] = None

    # ------------------------------------------------------------ 读写

    def _guard(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def ensure_loaded(self) -> None:
        if self._loaded:
            return
        async with self._guard():
            if self._loaded:
                return
            self._load()
            self._loaded = True

    def _load(self) -> None:
        if self.path is None or not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning(f"布谷收集进度文件读取失败，先当作空进度：{exc}")
            return
        users = raw.get("users") if isinstance(raw, dict) else None
        if not isinstance(users, dict):
            return
        for user_id, kinds in users.items():
            if not isinstance(kinds, dict):
                continue
            bucket: Dict[str, Set[str]] = {kind: set() for kind in KINDS}
            for kind in KINDS:
                values = kinds.get(kind)
                if isinstance(values, list):
                    bucket[kind] = {str(value) for value in values}
            self._data[str(user_id)] = bucket

    def _serialize(self) -> str:
        payload = {
            "version": 1,
            "users": {
                user_id: {kind: sorted(bucket[kind]) for kind in KINDS}
                for user_id, bucket in self._data.items()
            },
        }
        return json.dumps(payload, ensure_ascii=False, indent=1)

    def _save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(self._serialize(), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            logger.warning(f"布谷收集进度写入失败（本次仅内存生效）：{exc}")

    def _bucket(self, user_id: str, *, create: bool = False) -> Optional[Dict[str, Set[str]]]:
        bucket = self._data.get(str(user_id))
        if bucket is None and create:
            bucket = {kind: set() for kind in KINDS}
            self._data[str(user_id)] = bucket
        return bucket

    # ------------------------------------------------------------ 查询

    def items(self, user_id: str, kind: str) -> Set[str]:
        bucket = self._bucket(user_id)
        return set(bucket.get(kind, set())) if bucket else set()

    def has(self, user_id: str, kind: str, key) -> bool:
        return str(key) in self.items(user_id, kind)

    def stats(self, user_id: str) -> Dict[str, int]:
        return {kind: len(self.items(user_id, kind)) for kind in KINDS}

    def total(self, user_id: str) -> int:
        return sum(self.stats(user_id).values())

    # ------------------------------------------------------------ 修改

    async def set(self, user_id: str, kind: str, key, value: bool) -> bool:
        await self.ensure_loaded()
        async with self._guard():
            bucket = self._bucket(user_id, create=True)
            assert bucket is not None
            if value:
                bucket[kind].add(str(key))
            else:
                bucket[kind].discard(str(key))
            self._save()
        return value

    async def toggle(self, user_id: str, kind: str, key) -> bool:
        """返回切换后的状态（True = 已收集）。"""
        await self.ensure_loaded()
        async with self._guard():
            bucket = self._bucket(user_id, create=True)
            assert bucket is not None
            text = str(key)
            if text in bucket[kind]:
                bucket[kind].discard(text)
                new_value = False
            else:
                bucket[kind].add(text)
                new_value = True
            self._save()
        return new_value

    async def clear(self, user_id: str, kind: Optional[str] = None) -> int:
        """清空某类（或全部）进度，返回清掉的条数。"""
        await self.ensure_loaded()
        async with self._guard():
            bucket = self._bucket(user_id)
            if bucket is None:
                return 0
            kinds = [kind] if kind in KINDS else list(KINDS)
            removed = sum(len(bucket[kind_name]) for kind_name in kinds)
            for kind_name in kinds:
                bucket[kind_name].clear()
            self._save()
        return removed
