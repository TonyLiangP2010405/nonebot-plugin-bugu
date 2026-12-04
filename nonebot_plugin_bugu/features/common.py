"""各功能模块共用的小东西：回复类型、运行环境、命令前缀、渲染包装。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Callable, Optional, Set, Union

import nonebot
from nonebot.log import logger

from ..api import BuguClient
from ..collection import KINDS, CollectionStore
from ..config import Config
from ..draw import DrawError
from ..fonts import FontError, FontSet

Reply = Union[str, bytes]


@dataclass
class ReplyEnv:
    """一次回复要用到的东西。"""

    client: BuguClient
    config: Config
    fonts: Optional[FontSet]
    user_id: str = ""
    store: Optional[CollectionStore] = None

    def collected(self, kind: str) -> Set[str]:
        """当前用户某一类的收集集合（没有登录态 / 没存过就是空集）。"""
        if self.store is None or not self.user_id:
            return set()
        return self.store.items(self.user_id, kind)

    def collected_ids(self, kind: str) -> Set[int]:
        """星海物种 / 菜谱的 key 是数字，这里直接转好。"""
        out: Set[int] = set()
        for value in self.collected(kind):
            try:
                out.add(int(value))
            except (TypeError, ValueError):
                continue
        return out

    @property
    def collected_totals(self) -> dict:
        """各类进度条数（用于「收藏」概览）。"""
        if self.store is None or not self.user_id:
            return {}
        return {kind: len(self.store.items(self.user_id, kind)) for kind in KINDS}

    def is_collected(self, kind: str, key) -> bool:
        if self.store is None or not self.user_id:
            return False
        return self.store.has(self.user_id, kind, key)

    @property
    def can_render(self) -> bool:
        return bool(self.config.bugu_image_enabled and self.fonts is not None)


def command_start() -> str:
    """当前 bot 的命令前缀，写进帮助里。"""
    try:
        starts = nonebot.get_driver().config.command_start
    except Exception:  # 没初始化 driver 时（单测）
        return "/"
    if not starts:
        return ""
    if "" in starts:
        return ""
    return sorted(starts)[0]


def usage(*lines: str) -> str:
    """把若干行用法拼成一段（自动补命令前缀，空行原样保留）。"""
    start = command_start()
    out = []
    for line in lines:
        out.append(f"{start}{line}" if line and not line.startswith(" ") else line)
    return "\n".join(out)


async def render_card(
    func: Callable[..., bytes],
    *args,
    label: str = "卡片",
    **kwargs,
) -> Optional[bytes]:
    """在线程里跑 Pillow 渲染；失败只记日志，返回 ``None`` 让调用方降级。"""
    try:
        return await asyncio.to_thread(func, *args, **kwargs)
    except (DrawError, FontError) as exc:
        logger.warning(f"{label}渲染失败：{exc}")
        return None
    except Exception:
        logger.opt(exception=True).error(f"{label}渲染异常")
        return None
