"""OneBot V11 的星光小站命令。"""

from __future__ import annotations

import asyncio
import re
from contextlib import suppress
from functools import lru_cache, partial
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
from ...config import STARLIGHT_ORIGIN, Config
from ...fonts import FontError
from ...help_card import render_help_card
from ...runtime import get_config, get_fonts
from ..artwork import load_bundled_artwork
from ..cards import render_cards
from ..common import TEXT_OPTION, command_start, render_card, send_reply, split_text_option
from .actions import CommunityActions
from .api import StarlightClient
from .catalog import (
    BY_NAME,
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
from .render import ARTWORK_KINDS, SOURCE, card_content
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
HELP_SECTIONS = (
    {
        "title": "星谷市集",
        "items": (
            ("星光 首页", "查看各频道今天的新动态"),
            ("星光 菜价 辣椒", "查各星球的收购价"),
            ("星光 商店 矮柜 页:2", "搜索格连商店并翻页"),
            ("星光 特色花卉", "找花卉与分享者"),
            ("星光 寄售 竹子", "找玩家寄售的物品"),
            ("星光 求购 木材", "看谁需要这个物品"),
        ),
    },
    {
        "title": "互助与联机",
        "items": (
            ("星光 互助", "浏览问答帖，带详情和编号看回复"),
            ("星光 问答 树胶怎么获得", "向站点问答助手提问"),
            ("星光 星空好友", "查交友和互助征集"),
            ("星光 组队", "查组队，带加入和编号报名"),
            ("星光 菜价 发布", "看发布用法，也适用于其他频道"),
        ),
    },
    {
        "title": "分享与活动",
        "items": (
            ("星光 社区活动", "查看活动时间、报名与规则"),
            ("星光 星球分享", "浏览星球和谷地工坊作品"),
            ("星光 蓝图 音乐", "按分类查看蓝图和分享码"),
            ("星光 小栖地", "查询所需家具和库存"),
            ("星光 邀请码", "查看活动邀请"),
            ("星光 排行 草鱼", "查物种体型与捕获排行"),
            ("星光 公告", "查看小站更新"),
        ),
    },
    {
        "title": "个人与订阅",
        "note": "私聊机器人",
        "items": (
            ("星光 绑定", "管理游戏资料与星空码"),
            ("星光 我的", "查看从机器人发布的记录"),
            ("星光 订阅", "管理菜价、物品与 QQ 提醒"),
            ("星光 收藏", "查看收藏，也可查历史、好友簿与模板"),
        ),
    },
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
    prefix = command_start()
    return "\n".join(
        (
            "星光小站 · 社区命令",
            *(
                f"{prefix}{command}　{description}"
                for section in HELP_SECTIONS
                for command, description in section["items"]
            ),
            f"复制全文时，在命令末尾加 {TEXT_OPTION}",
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


async def reply_messages(
    reply: str,
    command: str,
    config: Config,
    *,
    text_only: bool = False,
    site: StarlightClient | None = None,
) -> tuple[Message, ...]:
    if text_only or not config.bugu_image_enabled:
        return (Message(MessageSegment.text(reply)),)
    try:
        fonts = get_fonts(config)
    except FontError as exc:
        logger.warning(f"星光小站没有可用字体，改为纯文字：{exc}")
        return (Message(MessageSegment.text(reply)),)

    if reply == help_text():
        image = await render_card(
            render_help_card,
            command_start(),
            fonts=fonts,
            sections=HELP_SECTIONS,
            split_at=2,
            title="星光小站 · 怎么用",
            subtitle="频道记录出图，编号、码和链接可在图下复制。",
            source=SOURCE,
            hint=f"需要全文时加 {TEXT_OPTION}",
            label="星光小站帮助",
        )
        if image is None:
            return (Message(MessageSegment.text(reply)),)
        return (
            Message(MessageSegment.image(image)),
            Message(MessageSegment.text(STARLIGHT_ORIGIN)),
        )

    word, _, rest = command.partition(" ")
    operation = rest.split(maxsplit=1)[0] if rest else ""
    channel = BY_NAME.get(word)
    title = channel.name if channel else word or "星光小站"
    clipboard_code = (
        operation == "复制"
        and channel is not None
        and channel.home == "star_blueprint"
        and bool(re.fullmatch(r"[A-Za-z0-9_-]{4,64}", reply))
    )
    detail = operation == "详情" or rest.startswith("帖子 详情 ")
    content = await asyncio.to_thread(
        card_content,
        reply,
        title,
        detail=detail,
        copy_commands=word in {"历史", "收藏"} or (word == "模板" and operation == "使用"),
        artwork_kinds=ARTWORK_KINDS.get(channel.home or channel.api, ()) if channel else (),
    )
    icons = await asyncio.to_thread(
        load_bundled_artwork, [section.icon_url for section in content.sections]
    )
    if site is not None:
        urls = dict.fromkeys(
            filter(
                None,
                (
                    content.preview_url,
                    *(
                        section.thumbnail_url
                        for section in content.sections
                        if section.icon_url not in icons
                    ),
                ),
            )
        )

        async def fetch(url: str):
            with suppress(asyncio.TimeoutError):
                return await asyncio.wait_for(site.get_preview(url), timeout=4)
            return None

        covers = (
            dict(zip(urls, await asyncio.gather(*(fetch(url) for url in urls)))) if urls else {}
        )
    else:
        covers = {}
    images = await render_card(
        render_cards,
        content,
        fonts=fonts,
        images={**icons, **covers},
        preview=covers.get(content.preview_url),
        source=SOURCE,
        badge="星光小站",
        hint="翻页加 页:数字" if content.page_label else "",
        label="星光小站卡片",
    )
    if not images:
        return (Message(MessageSegment.text(reply)),)
    cards = Message([MessageSegment.image(image) for image in images])
    copy_text = reply if clipboard_code else content.copy_text
    if copy_text:
        return cards, Message(MessageSegment.text(copy_text))
    return (cards,)


async def run(matcher, event: MessageEvent, msg: Message, channel: str = "") -> None:
    config = get_config()
    if not config.bugu_starlight_enabled:
        await matcher.finish("星光小站功能已关闭。")
    key = f"{event.self_id}:{event.user_id}"
    if key in _inflight:
        await matcher.finish("上一条星光小站命令还在处理。")
    args, text_only = split_text_option(msg.extract_plain_text())
    text = " ".join(filter(None, [channel, args]))
    if len(text) > 2300:
        await matcher.finish("命令太长，请分开提交。")
    _inflight.add(key)
    try:
        site = None
        try:
            images = [
                str(segment.data.get("url") or "") for segment in msg if segment.type == "image"
            ]
            videos = [
                str(segment.data.get("url") or segment.data.get("file") or "")
                for segment in msg
                if segment.type == "video"
            ]
            site = client()
            actions = CommunityActions(
                site, state(), key, images, chat=event.get_session_id(), videos=videos
            )
            reply = await dispatch(actions, text, private=isinstance(event, PrivateMessageEvent))
        except BuguError as exc:
            reply = exc.message
        except Exception as exc:
            # HTTP 异常链可能含有发布凭证或图片下载地址。
            logger.warning(f"星光小站命令失败（{type(exc).__name__}）")
            reply = "星光小站发生错误，请稍后再试。"
        messages = await reply_messages(reply, text, config, text_only=text_only, site=site)
        await send_reply(matcher.send, messages, reply)
    finally:
        _inflight.discard(key)
    await matcher.finish()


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
    config = get_config()
    if not config.bugu_starlight_enabled:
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
                messages = await reply_messages(text, "订阅 通知", config)
                await send_reply(
                    partial(bot.send_private_msg, user_id=int(user_id)), messages, text
                )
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
