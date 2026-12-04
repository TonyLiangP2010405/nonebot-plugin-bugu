"""命令实现。

对外命令（群聊 / 私聊都支持）：

* ``星海地图 [区域]`` —— 区域地图卡片 / 区域列表
* ``星海点位 <点位名>`` —— 点位详情卡片
* ``星海查 <关键词>`` —— 跨区域搜索
* ``星海 <任意词>`` —— 智能识别；``星海刷新`` 是超管用的缓存命令

业务都写成 ``reply_*`` 函数，返回 ``str`` 或 ``bytes``（PNG）。
命令层只负责取参、兜底和发送，方便单独测试；帮助类回复不会去拉网络数据。
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Dict, Optional, Union

import nonebot
from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message, MessageEvent, MessageSegment
from nonebot.log import logger
from nonebot.params import CommandArg
from nonebot.permission import SUPERUSER

from . import text as textlib
from .api import BuguError, StarSeaClient
from .config import Config
from .fonts import FontError, FontSet
from .models import SeaMap, SeaPoint, StarSeaData
from .render import RenderError, render_map_card, render_point_card
from .runtime import get_client, get_config, get_fonts
from .search import find_maps, find_points, resolve_query, search_points

Reply = Union[str, bytes]

PRIORITY = 12
HELP_WORDS = {"帮助", "help", "?", "？", "菜单"}

starsea = on_command("星海", priority=PRIORITY, block=True)
starsea_map = on_command("星海地图", aliases={"星图"}, priority=PRIORITY, block=True)
starsea_point = on_command("星海点位", aliases={"星点"}, priority=PRIORITY, block=True)
starsea_search = on_command("星海查", aliases={"星海搜索"}, priority=PRIORITY, block=True)
starsea_refresh = on_command("星海刷新", priority=PRIORITY, block=True, permission=SUPERUSER)


# ------------------------------------------------------------------ 运行环境


@dataclass
class ReplyEnv:
    """一次回复用到的东西，打包传给下面的函数。"""

    client: StarSeaClient
    config: Config
    fonts: Optional[FontSet]

    @property
    def can_render(self) -> bool:
        return bool(self.config.bugu_image_enabled and self.fonts is not None)


class Cooldown:
    """按用户做的简单冷却，防止连点把图渲爆。"""

    def __init__(self) -> None:
        self._last: Dict[str, float] = {}

    def remaining(self, key: str, seconds: int) -> float:
        now = time.monotonic()
        last = self._last.get(key)
        if seconds and last is not None and now - last < seconds:
            return seconds - (now - last)
        self._last[key] = now
        if len(self._last) > 4096:
            threshold = now - max(60, seconds * 4)
            self._last = {k: v for k, v in self._last.items() if v >= threshold}
        return 0.0


_cooldown = Cooldown()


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


# ------------------------------------------------------------------ 渲染


async def _map_png(env: ReplyEnv, data: StarSeaData, sea_map: SeaMap) -> Optional[bytes]:
    if not env.can_render:
        return None
    raw = await env.client.get_image(sea_map.image)
    try:
        return await asyncio.to_thread(render_map_card, data, sea_map, raw, fonts=env.fonts)
    except (RenderError, FontError) as exc:
        logger.warning(f"星海地图卡片渲染失败：{exc}")
        return None


async def _point_png(
    env: ReplyEnv, data: StarSeaData, sea_map: SeaMap, point: SeaPoint
) -> Optional[bytes]:
    if not env.can_render:
        return None
    species = data.species_of(point)
    images = await env.client.get_images([point.header] + [sp.icon for sp in species if sp.has_icon])
    icons = {sp.id: images.get(sp.icon) for sp in species}
    try:
        return await asyncio.to_thread(
            render_point_card,
            data,
            sea_map,
            point,
            images.get(point.header),
            icons,
            fonts=env.fonts,
        )
    except (RenderError, FontError) as exc:
        logger.warning(f"星海点位卡片渲染失败：{exc}")
        return None


# ------------------------------------------------------------------ 具体回复


async def _map_reply(data: StarSeaData, sea_map: SeaMap, env: ReplyEnv) -> Reply:
    png = await _map_png(env, data, sea_map)
    return png if png is not None else textlib.map_text(data, sea_map)


async def _point_reply(data: StarSeaData, sea_map: SeaMap, point: SeaPoint, env: ReplyEnv) -> Reply:
    png = await _point_png(env, data, sea_map, point)
    return png if png is not None else textlib.point_text(data, sea_map, point)


async def _map_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not data.maps:
        return textlib.empty_text()
    if not arg:
        return textlib.map_list_text(data)

    maps = find_maps(data, arg)
    if not maps:
        return await _smart_with_data(data, arg, env)
    if len(maps) > 1:
        return textlib.map_choices_text(maps, arg)
    return await _map_reply(data, maps[0], env)


async def _point_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return (
            f"用法：{command_start()}星海点位 <点位名>\n"
            f"例：{command_start()}星海点位 迷途小屋之屿\n"
            f"不知道点位名？先发 {command_start()}星海地图 H83 看看"
        )

    points = find_points(data, arg)
    if not points:
        suggestions = resolve_query(data, arg).suggestions
        return textlib.not_found_text(arg, suggestions)
    if len(points) > 1:
        exact = [item for item in points if item[1].name == arg.strip()]
        if len(exact) == 1:
            return await _point_reply(data, exact[0][0], exact[0][1], env)
        return textlib.point_choices_text(points, arg)
    return await _point_reply(data, points[0][0], points[0][1], env)


async def _search_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return (
            f"用法：{command_start()}星海查 <物种名 / 大类 / 点位名>\n"
            f"例：{command_start()}星海查 三色锦鲤\n"
            f"　　{command_start()}星海查 河鱼"
        )

    resolution = resolve_query(data, arg, limit=env.config.bugu_search_limit)
    if resolution.kind == "species" and resolution.species:
        return textlib.species_text(data, resolution.species[0])
    if resolution.kind == "point" and len(resolution.points) == 1:
        sea_map, point = resolution.points[0]
        return await _point_reply(data, sea_map, point, env)

    hits = search_points(data, arg)
    if not hits:
        return textlib.not_found_text(arg, resolution.suggestions)
    return textlib.search_text(data, hits, arg, limit=env.config.bugu_search_limit)


async def _smart_with_data(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    """已经有数据时的智能解析（``星海`` 命令和 ``星海地图`` 的兜底都走这里）。"""
    resolution = resolve_query(data, arg, limit=env.config.bugu_search_limit)
    if resolution.kind == "map":
        if len(resolution.maps) == 1:
            return await _map_reply(data, resolution.maps[0], env)
        return textlib.map_choices_text(resolution.maps, arg)
    if resolution.kind == "point" and len(resolution.points) == 1:
        sea_map, point = resolution.points[0]
        return await _point_reply(data, sea_map, point, env)
    if resolution.kind == "species" and resolution.species:
        return textlib.species_text(data, resolution.species[0])
    if resolution.kind == "search" and resolution.hits:
        return textlib.search_text(
            data, resolution.hits, arg, limit=env.config.bugu_search_limit
        )
    return textlib.not_found_text(arg, resolution.suggestions)


# ------------------------------------------------------------------ 命令入口


async def reply_map(arg: str, env: ReplyEnv) -> Reply:
    data = await env.client.get_data()
    return await _map_command(data, arg, env)


async def reply_point(arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return await _point_command(None, arg, env)  # type: ignore[arg-type]
    data = await env.client.get_data()
    return await _point_command(data, arg, env)


async def reply_search(arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return await _search_command(None, arg, env)  # type: ignore[arg-type]
    data = await env.client.get_data()
    return await _search_command(data, arg, env)


async def reply_smart(arg: str, env: ReplyEnv) -> Reply:
    """``星海 <任意词>``：帮助 / 子命令 / 智能识别。"""
    arg = (arg or "").strip()
    if not arg or arg in HELP_WORDS:
        return textlib.help_text(command_start())

    # 允许当成子命令用：星海 地图 H83 / 星海 点位 xxx / 星海 查 xxx
    for keyword, handler in (
        ("星海地图", reply_map),
        ("星海点位", reply_point),
        ("星海查", reply_search),
        ("地图", reply_map),
        ("点位", reply_point),
        ("查", reply_search),
        ("搜索", reply_search),
    ):
        if arg.startswith(keyword):
            return await handler(arg[len(keyword) :].strip(), env)

    data = await env.client.get_data()
    return await _smart_with_data(data, arg, env)


# ------------------------------------------------------------------ 命令层


def _as_segment(reply: Reply) -> Union[str, MessageSegment]:
    return MessageSegment.image(reply) if isinstance(reply, bytes) else reply


def _prepare() -> ReplyEnv:
    """准备环境：配置、客户端、字体；字体不可用时静默降级成纯文字。"""
    config = get_config()
    client = get_client(config)
    fonts: Optional[FontSet] = None
    if config.bugu_image_enabled:
        try:
            fonts = get_fonts(config)
        except FontError as exc:
            logger.warning(f"星海地图没有可用字体，改为纯文字：{exc}")
    return ReplyEnv(client=client, config=config, fonts=fonts)


async def _run(
    matcher,
    event: MessageEvent,
    arg: Message,
    handler,
    *,
    matcher_name: str,
    cooldown: bool = False,
) -> None:
    env = _prepare()

    if cooldown and env.config.bugu_cooldown_seconds:
        key = f"{event.get_user_id()}:{matcher_name}"
        left = _cooldown.remaining(key, env.config.bugu_cooldown_seconds)
        if left > 0:
            await matcher.finish(f"慢一点，{left:.0f} 秒后再试")

    text = arg.extract_plain_text().strip()
    try:
        reply = await handler(text, env)
    except BuguError as exc:
        logger.warning(f"星海数据获取失败：{exc.message} {exc.detail}")
        await matcher.finish(f"获取星海数据失败：{exc.message}")
    except Exception:
        logger.opt(exception=True).error("星海地图处理异常")
        await matcher.finish("星海地图出错了，稍后再试一下")

    await matcher.finish(_as_segment(reply))


@starsea.handle()
async def _handle_smart(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea, event, arg, reply_smart, matcher_name="smart", cooldown=True)


@starsea_map.handle()
async def _handle_map(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea_map, event, arg, reply_map, matcher_name="map", cooldown=True)


@starsea_point.handle()
async def _handle_point(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea_point, event, arg, reply_point, matcher_name="point", cooldown=True)


@starsea_search.handle()
async def _handle_search(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea_search, event, arg, reply_search, matcher_name="search", cooldown=True)


@starsea_refresh.handle()
async def _handle_refresh() -> None:
    config = get_config()
    client = get_client(config)
    try:
        data = await client.get_data(force=True)
    except BuguError as exc:
        await starsea_refresh.finish(f"刷新失败：{exc.message}")
    removed = client.image_cache.clear() if client.image_cache is not None else 0
    await starsea_refresh.finish(
        f"已刷新：{len(data.maps)} 个区域 / {data.point_count} 个点位 / "
        f"{data.species_count} 种物种，清掉 {removed} 张缓存图片"
    )
