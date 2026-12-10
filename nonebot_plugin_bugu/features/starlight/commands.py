"""OneBot V11 的星光小站命令。"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from functools import lru_cache
from urllib.parse import urlencode

from nonebot import get_bots, get_driver, on_command
from nonebot.adapters.onebot.v11 import (
    Bot,
    Message,
    MessageEvent,
    MessageSegment,
    PrivateMessageEvent,
)
from nonebot.log import logger
from nonebot.params import CommandArg
from nonebot_plugin_localstore import get_plugin_data_dir

from ...api import BuguError
from ...config import STARLIGHT_ORIGIN
from ...runtime import get_config
from ..common import command_start
from .actions import CommunityActions
from .api import StarlightClient
from .catalog import (
    BY_NAME,
    CHANNELS,
    PLANET_POSTS,
    home_feed,
    list_args,
    object_data,
    objects,
    plain,
    read_channel,
    read_detail,
    safe_url,
)
from .profile import Profile
from .recognition import recognize, recognize_video
from .state import StarlightState
from .subscriptions import Subscriptions, notification_text

PRIORITY = 12
PORTALS = {
    "星谷交易": "/trade",
    "星谷社区": "/community",
    "发布": "/submit",
    "网页资料": "/profile",
    "网页订阅": "/subscriptions",
    "配置迁移": "/profile?tab=transfer",
    "视频识别": "/submit?type=gelian_shop",
    "条款": "/legal",
}
INTERACTIONS = {
    "回答",
    "关单",
    "撤回",
    "查发布",
    "加入",
    "退出",
    "点赞",
    "复制",
    "卖完",
    "报名",
    "取消报名",
    "报名名单",
    "接受",
    "举报",
}
PROFILE_COMMANDS = {"历史", "收藏", "好友簿", "模板"}
PRIVATE_COMMANDS = {"绑定", "我的", "订阅"} | PROFILE_COMMANDS
QUICK_COMMANDS = (
    "菜价",
    "商店",
    "寄售",
    "求购",
    "互助",
    "星空好友",
    "社区活动",
    "星球分享",
    "巨物排行",
    "邀请码",
    "星蓝图",
    "联机组队",
    "特色花卉",
    "小栖地",
)

starlight = on_command("星光", aliases={"星光小站"}, priority=PRIORITY, block=True)
_inflight: set[str] = set()
_push_task: asyncio.Task | None = None
_client: StarlightClient | None = None


def client() -> StarlightClient:
    global _client
    if _client is None:
        config = get_config()
        _client = StarlightClient(config.bugu_request_timeout, config.bugu_starlight_cache_ttl)
    return _client


@lru_cache(maxsize=1)
def state() -> StarlightState:
    return StarlightState(get_plugin_data_dir() / "starlight.sqlite3")


def help_text() -> str:
    prefix = command_start() + "星光"
    return "\n".join(
        (
            "星光小站 · 社区命令",
            f"{prefix} 首页　看各频道最新动态",
            f"{prefix} 菜价 辣椒　按作物查收购价",
            f"{prefix} 商店 矮柜 页:2　搜商品并翻页",
            f"{prefix} 蓝图 音乐　按类别找分享码",
            f"{prefix} 问答 树胶怎么获得　向站点 AI 提问",
            f"{prefix} 互助 详情 编号　读内容、图片链接和回复",
            f"{prefix} 组队 加入 编号　加入队伍",
            f"{prefix} 菜价 发布　查看该频道发布用法",
            f"{prefix} 绑定 / 我的 / 订阅　私聊管理资料、发布、提醒",
            f"{prefix} 收藏 / 好友簿 / 模板 / 历史　私聊管理个人记录",
            "频道：" + "、".join(channel.name for channel in CHANNELS),
            STARLIGHT_ORIGIN,
        )
    )


def portal_text(word: str) -> str:
    prefix = command_start() + "星光 "
    menus = {
        "星谷交易": ("今日菜价", "格连商店", "特色花卉", "寄售物品", "求购物品"),
        "星谷社区": ("星空好友", "社区活动", "星球分享", "星蓝图", "小栖地", "邀请码", "联机组队"),
    }
    lines = [
        word,
        *(prefix + channel for channel in menus.get(word, ())),
        STARLIGHT_ORIGIN + PORTALS[word],
    ]
    return "\n".join(lines)


async def dispatch(actions: CommunityActions, text: str, *, private: bool) -> str:
    word, _, rest = text.strip().replace("\u3000", " ").partition(" ")
    rest = rest.strip()
    if not word or word in {"帮助", "help", "?"}:
        return help_text()
    if word in PRIVATE_COMMANDS and not private:
        return f"请私聊机器人使用「{command_start()}星光 {word}」。"
    if word in PORTALS:
        return portal_text(word)
    if word in {"首页", "动态"}:
        return await home_feed(actions.client)
    if word == "问答":
        return await actions.ask(rest)
    if word == "绑定":
        return await actions.bind(rest)
    if word == "我的":
        return await actions.my_posts()
    if word == "订阅":
        return await Subscriptions(actions).run(rest)
    if word in PROFILE_COMMANDS:
        return await Profile(actions).run(word, rest)
    channel = BY_NAME.get(word)
    if channel is None:
        return help_text()
    verb, _, arg = rest.partition(" ")
    arg = arg.strip()
    if verb == "详情":
        reply = await read_detail(actions.client, channel, arg)
        await Profile(actions).viewed(channel, arg)
        return reply
    if verb == "发布":
        return await actions.publish(channel, arg)
    if verb in INTERACTIONS:
        return await actions.interact(channel, verb, arg)
    if verb == "识图" and channel.home in {"vegetable_price", "gelian_shop"}:
        return await recognize(actions, channel, arg)
    if verb == "视频识别" and channel.home == "gelian_shop":
        return await recognize_video(actions, arg)
    if verb == "今日作物" and channel.home == "vegetable_price":
        crops = await actions.client.data("admin/vegetable-preset/public")
        if not isinstance(crops, list):
            raise BuguError("暂时无法读取今日作物")
        return "今日收集的作物：" + "、".join(plain(crop) for crop in crops)
    if verb == "导出" and channel.home in {"vegetable_price", "gelian_shop"}:
        if channel.home == "vegetable_price":
            return STARLIGHT_ORIGIN + "/api/tickets/vegetable-prices/export"
        words = arg.split()
        file_type = words.pop(0).lower() if words else "txt"
        if file_type not in {"txt", "xlsx", "png"}:
            raise BuguError("用法：商店 导出 [txt/xlsx/png] [商品名] [页:2]")
        page, phrase, _ = list_args(words)
        parameters = urlencode({"format": file_type, "page": page, "search": phrase})
        return f"{STARLIGHT_ORIGIN}/api/shop/shop/items/export?{parameters}"
    if verb == "热搜" and channel.home in {"gelian_shop", "consignment"}:
        data = object_data(
            await actions.client.data(
                "shop/shop/items/hot",
                source="shop" if channel.home == "gelian_shop" else "consignment",
                limit=8,
            )
        )
        return "\n".join(
            [
                f"星光小站 · {channel.name}热搜",
                *(
                    f"{plain(row.get('keyword'))} · {plain(row.get('count'))} 次"
                    for row in objects(data.get("searched"))[:8]
                ),
            ]
        )
    if verb == "活动" and channel.home == "invite":
        data = object_data(await actions.client.data("invites/activities"))
        return (
            "\n\n".join(
                f"{plain(row.get('label'))}\n{plain(row.get('period'))}\n{safe_url(row.get('landing'))}"
                for row in objects(data.get("activities"))
            )
            or "暂无邀请码活动。"
        )
    if verb == "藏品" and channel.home == "ranking":
        data = await actions.client.data("rankings/categories")
        return (
            "\n".join(
                f"{plain(row.get('item_category'))} · {plain(row.get('count'))} 条 · 最大 {plain(row.get('max_size'))} 厘"
                for row in objects(data)
            )
            or "暂无排行分类。"
        )
    if verb == "帖子" and channel.home == "planet_share":
        subcommand, _, entry = arg.partition(" ")
        if subcommand == "详情":
            return await read_detail(actions.client, PLANET_POSTS, entry.strip())
        return await read_channel(actions.client, PLANET_POSTS, arg.split())
    return await read_channel(actions.client, channel, rest.split())


async def run(matcher, event: MessageEvent, msg: Message, channel: str = "") -> None:
    config = get_config()
    if not config.bugu_starlight_enabled:
        await matcher.finish("星光小站功能已关闭。")
    key = f"{event.self_id}:{event.user_id}"
    if key in _inflight:
        await matcher.finish("上一条星光小站命令还在处理。")
    text = " ".join(filter(None, [channel, msg.extract_plain_text().strip()]))
    if len(text) > 2300:
        await matcher.finish("命令太长，请分开提交。")
    _inflight.add(key)
    try:
        images = [str(segment.data.get("url") or "") for segment in msg if segment.type == "image"]
        videos = [
            str(segment.data.get("url") or segment.data.get("file") or "")
            for segment in msg
            if segment.type == "video"
        ]
        actions = CommunityActions(
            client(), state(), key, images, chat=event.get_session_id(), videos=videos
        )
        reply = await dispatch(actions, text, private=isinstance(event, PrivateMessageEvent))
    except BuguError as exc:
        reply = exc.message
    except Exception as exc:
        # HTTP 异常链可能含有发布凭证或图片下载地址。
        logger.warning(f"星光小站命令失败（{type(exc).__name__}）")
        reply = "星光小站发生错误，请稍后再试。"
    finally:
        _inflight.discard(key)
    await matcher.finish(MessageSegment.text(reply))


@starlight.handle()
async def _handle(event: MessageEvent, arg: Message = CommandArg()) -> None:
    await run(starlight, event, arg)


def _quick(channel: str):
    matcher = on_command(channel, priority=PRIORITY, block=True)

    @matcher.handle()
    async def _handle_quick(event: MessageEvent, arg: Message = CommandArg()) -> None:
        await run(matcher, event, arg, channel)

    return matcher


quick_matchers = {channel: _quick(channel) for channel in QUICK_COMMANDS}


async def _poll_once() -> None:
    if not get_config().bugu_starlight_enabled:
        return
    bots = get_bots()
    if not bots:
        return
    database = state()
    for account in await database.push_accounts():
        self_id, user_id = account.split(":", 1)
        bot = bots.get(self_id)
        if not isinstance(bot, Bot):
            continue
        try:
            sub = Subscriptions(CommunityActions(client(), database, account))
            rows = await sub.pending_push()
            if rows and await database.get(account, "push"):
                text = "星光小站 · 订阅通知\n\n" + "\n\n".join(map(notification_text, rows))
                await bot.send_private_msg(user_id=int(user_id), message=MessageSegment.text(text))
                await sub.record_push(rows)
        except Exception as exc:
            logger.warning(f"星光小站通知暂未送达（{type(exc).__name__}）")


async def _poll() -> None:
    while True:
        await asyncio.sleep(180)
        try:
            await _poll_once()
        except Exception as exc:
            logger.warning(f"星光小站通知轮询失败（{type(exc).__name__}）")


@get_driver().on_startup
async def _start() -> None:
    global _push_task
    if get_config().bugu_starlight_enabled:
        _push_task = asyncio.create_task(_poll(), name="bugu-starlight-notifications")


@get_driver().on_shutdown
async def _shutdown() -> None:
    global _push_task, _client
    if _push_task is not None:
        _push_task.cancel()
        with suppress(asyncio.CancelledError):
            await _push_task
        _push_task = None
    if _client is not None:
        await _client.aclose()
        _client = None
