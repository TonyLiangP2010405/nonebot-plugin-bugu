"""各功能模块共用的小东西：回复类型、运行环境、命令前缀、渲染包装。"""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple, Union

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


# ------------------------------------------------------------------ 分页


def paginate(
    items: Sequence,
    page: int,
    per_page: int = 15,
) -> Tuple[List, int, int]:
    """按页切片，返回 ``(当前页内容, 实际页码, 总页数)``。"""
    total_pages = max(1, math.ceil(len(items) / max(1, per_page)))
    page = min(max(1, int(page or 1)), total_pages)
    start = (page - 1) * per_page
    return list(items[start : start + per_page]), page, total_pages


def split_page(tokens: Sequence[str]) -> Tuple[List[str], int]:
    """最后一个纯数字 token 当作页码：``["简单", "2"]`` → ``(["简单"], 2)``。"""
    items = [token for token in tokens if token]
    if items and items[-1].isdigit():
        return items[:-1], int(items[-1])
    return items, 1


def page_footer(current: int, total: int, command: str, spec: str = "") -> str:
    """分页页脚：告诉用户怎么翻页 / 看详情。"""
    suffix = f" {spec}" if spec else ""
    if current < total:
        return usage(f"{command}{suffix} {current + 1} 看下一页")
    return usage(f"{command}{suffix} 1 回到第一页")
