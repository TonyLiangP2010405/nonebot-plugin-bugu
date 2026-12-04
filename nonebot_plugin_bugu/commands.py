"""命令注册与分发。

四个模块各自把业务写在 ``features/<模块>/reply.py`` 里，
这里只负责：取参、跑环境、冷却、异常兜底、把 ``str`` / ``bytes`` 发出去。
"""

from __future__ import annotations

import time
from typing import Callable, Dict, Optional

from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message, MessageEvent, MessageSegment
from nonebot.log import logger
from nonebot.params import CommandArg
from nonebot.permission import SUPERUSER

from .api import BuguError
from .features import collection as collection_feature
from .features.common import Reply, ReplyEnv, command_start
from .features.flowers import reply as flower_feature
from .features.neighbors import reply as neighbor_feature
from .features.recipes import reply as recipe_feature
from .features.starsea import reply as starsea_feature
from .fonts import FontError, FontSet
from .runtime import get_client, get_config, get_fonts, get_store

PRIORITY = 12

HELP_WORDS = {"帮助", "help", "?", "？", "菜单"}

bugu = on_command("布谷", priority=PRIORITY, block=True)
starsea = on_command("星海", priority=PRIORITY, block=True)
starsea_map = on_command("星海地图", aliases={"星图"}, priority=PRIORITY, block=True)
starsea_point = on_command("星海点位", aliases={"星点"}, priority=PRIORITY, block=True)
starsea_search = on_command("星海查", aliases={"星海搜索"}, priority=PRIORITY, block=True)
recipe = on_command("菜谱", priority=PRIORITY, block=True)
recipe_search = on_command("菜谱查", aliases={"菜谱搜索"}, priority=PRIORITY, block=True)
neighbor = on_command("友邻", aliases={"友邻备忘"}, priority=PRIORITY, block=True)
flower = on_command("鲜花", aliases={"花谱", "鲜花培育"}, priority=PRIORITY, block=True)
collection = on_command("收藏", aliases={"布谷收藏"}, priority=PRIORITY, block=True)
refresh = on_command("布谷刷新", priority=PRIORITY, block=True, permission=SUPERUSER)


# ------------------------------------------------------------------ 环境


class Cooldown:
    """按用户 + 命令的简单冷却，防止连点把图渲爆。"""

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


def _env(event: Optional[MessageEvent]) -> ReplyEnv:
    config = get_config()
    client = get_client(config)
    store = get_store(config)
    fonts: Optional[FontSet] = None
    if config.bugu_image_enabled:
        try:
            fonts = get_fonts(config)
        except FontError as exc:
            logger.warning(f"布谷工具箱没有可用字体，改为纯文字：{exc}")
    user_id = event.get_user_id() if event is not None else ""
    return ReplyEnv(client=client, config=config, fonts=fonts, user_id=user_id, store=store)


def _as_segment(reply: Reply):
    return MessageSegment.image(reply) if isinstance(reply, bytes) else reply


# ------------------------------------------------------------------ 帮助


def help_text() -> str:
    start = command_start()
    return "\n".join(
        [
            "布谷工具箱 · 星布谷地小助手",
            "",
            "【星海地图】",
            f"　{start}星海 <词>　智能识别区域 / 点位 / 物种",
            f"　{start}星海地图 [区域]　区域地图卡片",
            f"　{start}星海点位 <点位名>　点位详情",
            f"　{start}星海查 <物种 / 大类>　跨区域搜索",
            "",
            "【菜谱】",
            f"　{start}菜谱 <菜名 / 编号>　菜谱卡片",
            f"　{start}菜谱查 <食材 / 类型 / 厨具>　搜索筛选",
            f"　{start}菜谱 随机　随手看一道",
            "",
            "【友邻备忘】",
            f"　{start}友邻　友邻名单",
            f"　{start}友邻 <名字> [喜爱/好感/反感/关于]　档案卡与词条",
            "",
            "【鲜花培育】",
            f"　{start}鲜花　品种列表",
            f"　{start}鲜花 <品种 / 花名>　杂交配方与花色",
            "",
            "【收集进度】",
            f"　{start}收藏　总览",
            f"　{start}收藏 <名字>　标记 / 取消",
            f"　{start}收藏 星海 / 鲜花 / 菜谱　分类进度",
            "",
            "数据来源：布谷工具箱 bugu.nsun200512.cc",
        ]
    )


# ------------------------------------------------------------------ 分发


async def _run(
    matcher,
    event: MessageEvent,
    arg: Message,
    handler: Callable[[str, ReplyEnv], object],
    *,
    matcher_name: str,
    cooldown: bool = True,
) -> None:
    env = _env(event)
    if env.store is not None:
        await env.store.ensure_loaded()

    if cooldown and env.config.bugu_cooldown_seconds:
        left = _cooldown.remaining(f"{env.user_id}:{matcher_name}", env.config.bugu_cooldown_seconds)
        if left > 0:
            await matcher.finish(f"慢一点，{left:.0f} 秒后再试")

    text = arg.extract_plain_text().strip()
    try:
        reply = await handler(text, env)
    except BuguError as exc:
        logger.warning(f"布谷数据获取失败：{exc.message} {exc.detail}")
        await matcher.finish(f"获取数据失败：{exc.message}")
    except Exception:
        logger.opt(exception=True).error("布谷工具箱处理异常")
        await matcher.finish("出错了，稍后再试一下")

    await matcher.finish(_as_segment(reply))


async def _help_reply(text: str, env: ReplyEnv) -> Reply:
    return help_text()


@bugu.handle()
async def _handle_bugu(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(bugu, event, arg, _help_reply, matcher_name="help", cooldown=False)


@starsea.handle()
async def _handle_starsea(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea, event, arg, starsea_feature.reply_smart, matcher_name="starsea")


@starsea_map.handle()
async def _handle_starsea_map(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea_map, event, arg, starsea_feature.reply_map, matcher_name="starsea_map")


@starsea_point.handle()
async def _handle_starsea_point(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea_point, event, arg, starsea_feature.reply_point, matcher_name="starsea_point")


@starsea_search.handle()
async def _handle_starsea_search(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(starsea_search, event, arg, starsea_feature.reply_search, matcher_name="starsea_search")


@recipe.handle()
async def _handle_recipe(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(recipe, event, arg, recipe_feature.reply_recipes, matcher_name="recipe")


@recipe_search.handle()
async def _handle_recipe_search(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(recipe_search, event, arg, recipe_feature.reply_search, matcher_name="recipe_search", cooldown=False)


@neighbor.handle()
async def _handle_neighbor(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(neighbor, event, arg, neighbor_feature.reply_neighbors, matcher_name="neighbor")


@flower.handle()
async def _handle_flower(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(flower, event, arg, flower_feature.reply_flowers, matcher_name="flower")


@collection.handle()
async def _handle_collection(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await _run(collection, event, arg, collection_feature.reply_collection, matcher_name="collection", cooldown=False)


@refresh.handle()
async def _handle_refresh() -> None:
    config = get_config()
    client = get_client(config)
    try:
        data = await client.preload_all(force=True)
    except BuguError as exc:
        await refresh.finish(f"刷新失败：{exc.message}")

    removed = client.clear_image_cache()
    stars = data["starsea"]
    recipes = data["recipes"]
    flowers = data["flowers"]
    neighbors = data["neighbors"]
    await refresh.finish(
        "已刷新："
        f"菜谱 {recipes.count} 道 · "
        f"星海 {len(stars.maps)} 图 {stars.point_count} 点位 {stars.species_count} 物种 · "
        f"友邻 {len(neighbors.neighbors)} 位 · "
        f"鲜花 {len(flowers.species)} 品种 {len(flowers.flowers)} 朵，"
        f"清掉 {removed} 张缓存图片"
    )
