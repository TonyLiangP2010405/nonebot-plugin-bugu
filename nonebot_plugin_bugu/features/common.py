"""各功能模块共用的小东西：回复类型、运行环境、命令前缀、渲染包装。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Callable, Optional, Union

import nonebot
from nonebot.log import logger

from ..api import BuguClient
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
