"""星光小站的公开频道、筛选与展示。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import urljoin, urlsplit

from ...api import BuguError
from ...config import STARLIGHT_ORIGIN
from .api import StarlightClient

CHINA_TIME = timezone(timedelta(hours=8))
PAGE_SIZE = 5
ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
TAGS = re.compile(r"<[^>]+>")
PHASES = {"报名中": "signup", "未开始": "upcoming", "进行中": "ongoing", "已结束": "ended"}
BLUEPRINT_TYPES = {"建筑": "building", "实用": "utility", "音乐": "music"}
INVITE_TYPES = {"星愿礼": "lottery", "杏鲍菇": "lottery", "好星友": "team_up"}
RANK_TYPES = {"鱼类": "fish", "昆虫": "insect", "海岸生物": "marine", "海洋生物": "marine"}
SORTS = {"最新": "published_at", "点赞": "likes", "回复": "reply_count", "收藏": "collect_count"}


@dataclass(frozen=True)
class Channel:
    name: str
    path: str
    api: str
    aliases: tuple[str, ...] = ()
    home: str = ""
    query: str = ""
    kind: str = ""
    detail: bool = False
    facets: dict[str, str] = field(default_factory=dict)


CHANNELS = (
    Channel(
        "今日菜价",
        "/trade/vegetable-price",
        "tickets",
        ("菜价",),
        "vegetable_price",
        "crop",
        "vegetable_price",
    ),
    Channel("格连商店", "/trade/shop", "shop/shop/items", ("商店",), "gelian_shop", "search"),
    Channel("特色花卉", "/trade/shop/flowers", "featured-flowers", ("花卉种子",), query="flower"),
    Channel(
        "寄售物品",
        "/trade/consignment",
        "shop/consignment/items",
        ("寄售",),
        "consignment",
        "search",
    ),
    Channel("求购物品", "/trade/wanted", "shop/wanted/items", ("求购",), "wanted", "search"),
    Channel("星谷互助", "/qa-help", "tickets", ("互助",), "qa_help", "keyword", "qa_help", True),
    Channel(
        "星空好友",
        "/friend-request",
        "tickets",
        ("好友",),
        "friend_request",
        "keyword",
        "friend_request",
        True,
    ),
    Channel(
        "社区活动",
        "/community/activities",
        "activities",
        ("活动",),
        "activity",
        "keyword",
        detail=True,
        facets=PHASES,
    ),
    Channel(
        "星球分享",
        "/community/planet-share",
        "planet-share",
        (),
        "planet_share",
        "uid",
        detail=True,
    ),
    Channel("巨物排行榜", "/ranking", "rankings", ("巨物排行", "排行"), "ranking", detail=True),
    Channel(
        "邀请码", "/community/invite", "invites", (), "invite", "activity", facets=INVITE_TYPES
    ),
    Channel(
        "星蓝图",
        "/community/blueprint",
        "blueprints",
        ("蓝图",),
        "star_blueprint",
        "category",
        detail=True,
        facets=BLUEPRINT_TYPES,
    ),
    Channel("联机组队", "/community/team", "team-up", ("组队",), "team_up", "game", detail=True),
    Channel("站点公告", "/announcements", "announcements", ("公告",), detail=True),
    Channel("小栖地", "/community/blueprint/habitat", "habitats", ("栖地",)),
)
BY_NAME = {name: channel for channel in CHANNELS for name in (channel.name, *channel.aliases)}
BY_HOME = {channel.home: channel for channel in CHANNELS if channel.home}
PLANET_POSTS = Channel(
    "米游社星球分享",
    "/community/planet-share",
    "tickets",
    query="keyword",
    kind="planet_share",
    detail=True,
)


def plain(value, limit: int = 100) -> str:
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    text = " ".join(TAGS.sub(" ", unescape(str(value))).split())
    return text if len(text) <= limit else f"{text[: limit - 1]}…"


def safe_url(value, *, relative: bool = False) -> str:
    if not isinstance(value, str) or not value or any(char.isspace() for char in value):
        return ""
    if relative and value.startswith("/") and not value.startswith("//"):
        value = urljoin(STARLIGHT_ORIGIN, value)
    try:
        url = urlsplit(value)
        if (
            url.scheme in {"https", "http"}
            and url.hostname
            and not url.username
            and not url.password
        ):
            return value
    except ValueError:
        pass
    return ""


def date_text(value) -> str:
    if isinstance(value, str) and "T" in value:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return (
                dt.astimezone(CHINA_TIME).strftime("%Y-%m-%d %H:%M")
                if dt.tzinfo
                else dt.strftime("%Y-%m-%d %H:%M")
            )
        except ValueError:
            pass
    return plain(value, 35)


def record_id(value) -> str:
    value = str(value)
    if not ID_PATTERN.fullmatch(value):
        raise BuguError("记录编号无效，请复制列表里的编号")
    return value


def objects(value) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def object_data(value) -> dict:
    if not isinstance(value, dict):
        raise BuguError("星光小站返回了意外的数据结构")
    return value


def rows_in(data: dict) -> list[dict]:
    for key in ("items", "tickets", "rankings"):
        if isinstance(data.get(key), list):
            return objects(data[key])
    raise BuguError("星光小站返回了意外的列表格式")


def first(record: dict, *keys: str):
    return next((record[key] for key in keys if record.get(key) not in (None, "")), "")


def title(record: dict) -> str:
    return (
        plain(
            first(
                record, "item_name", "itemName", "related_name", "flower", "title", "name", "code"
            ),
            75,
        )
        or "无标题"
    )


def row_text(channel: Channel, row: dict, *, details: bool = False, show_id: bool = True) -> str:
    name = title(row)
    fields = []
    if channel.home == "vegetable_price":
        price = plain(row.get("related_value"))
        crop_prices = plain(row.get("crops_data")).replace(",", "、")
        fields.append(f"{price} 碎钱" if price else crop_prices)
    elif channel.home == "ranking":
        size = plain(first(row, "size_value", "related_value", "maxValue"))
        if size:
            fields.append(f"{size} {plain(row.get('unit')) or '厘'}")
        if row.get("capture_count"):
            fields.append(f"捕获 {plain(row['capture_count'])} 次")
        if row.get("is_iridescent") is True:
            fields.append("幻彩")
    elif channel.home in {"gelian_shop", "consignment", "wanted"}:
        count = plain(row.get("item_count"))
        price = plain(first(row, "catalog_price", "price"))
        if count:
            fields.append(f"×{count}")
        if price:
            fields.append(f"{price} 碎钱")
        if row.get("offer_count"):
            fields.append(f"{plain(row['offer_count'])} 人报名")
    elif channel.home == "team_up":
        fields.extend(
            (
                plain(row.get("game")),
                f"{row.get('memberCount', '？')}/{row.get('maxPlayers', '？')} 人",
            )
        )
    elif channel.home == "star_blueprint":
        category = {v: k for k, v in BLUEPRINT_TYPES.items()}.get(plain(row.get("category")), "")
        code = plain(row.get("blueprintCode"))
        fields.extend((category, f"蓝图码 {code}" if code else ""))
    elif channel.home == "invite":
        code = plain(row.get("code"))
        fields.append(f"邀请码 {code}" if code else "图片分享")
    elif channel.home == "activity":
        fields.append(next((label for label, key in PHASES.items() if key == row.get("phase")), ""))
    elif channel.home == "planet_share":
        if row.get("likeCount"):
            fields.append(f"{plain(row['likeCount'])} 赞")
    elif channel.kind and row.get("reply_count"):
        fields.append(f"{plain(row['reply_count'])} 条回复")
    fields.append(
        plain(
            first(
                row,
                "authorName",
                "author_name",
                "author",
                "uploader_name",
                "uploaderName",
                "organizer",
            )
        )
    )
    lines = [" · ".join(filter(None, (name, *fields)))]
    metadata = [
        date_text(
            first(
                row,
                "startAt",
                "start_at",
                "start_time",
                "published_at",
                "publishAt",
                "created_at",
                "createdAt",
            )
        ),
    ]
    code = plain(first(row, "star_code", "starCode"))
    if code:
        metadata.append(f"星空码 {code}")
    if show_id and row.get("id") is not None:
        metadata.append(f"编号 {plain(row['id'], 80)}")
    if any(metadata):
        lines.append(" · ".join(filter(None, metadata)))
    content = plain(first(row, "detail", "content", "description", "notes"), 900 if details else 85)
    if content and channel.home != "vegetable_price":
        lines.append(content)
    if details:
        for label, keys in (
            ("报名", ("signup_time", "signup_start_at")),
            ("报名截止", ("signup_end_at",)),
            ("结束", ("end_at", "end_time")),
            ("奖励", ("reward",)),
        ):
            value = (
                date_text(first(row, *keys)) if label != "奖励" else plain(row.get("reward"), 220)
            )
            if value:
                lines.append(f"{label} {value}")
        for label, keys in (
            ("原帖", ("miyoushe_url", "sourcePostUrl")),
            ("分享原图", ("originalUrl",)),
            ("3D 效果", ("render3d",)),
            ("3D 侧视", ("render3dAlt",)),
            ("2D 俯视", ("render2d",)),
            ("图片", ("imageUrl", "image_url", "imageThumbUrl")),
        ):
            url = safe_url(first(row, *keys), relative=True)
            if url:
                lines.append(f"{label} {url}")
    else:
        # 频道列表已有站点封面。优先选缩略图，分享作品优先选渲染图。
        image_url = safe_url(
            first(
                row,
                "thumbnail_url",
                "imageThumbUrl",
                "render3d",
                "render2d",
                "imageUrl",
                "image_url",
                "originalUrl",
            ),
            relative=True,
        )
        if image_url.startswith(f"{STARLIGHT_ORIGIN}/uploads/"):
            lines.append(f"配图 {image_url}")
    link = safe_url(first(row, "link", "url"))
    if link:
        lines.append(link)
    elif channel.home == "activity" and row.get("link_type") == "group":
        group = plain(row.get("link"), 20)
        if group:
            lines.append(f"QQ 群 {group}")
    return "\n".join(lines)


def page_text(channel: Channel, rows: list[dict], page: int, total_pages) -> str:
    pages = f" / {total_pages}" if str(total_pages).isdigit() and int(total_pages) else ""
    intro = f"星光小站 · {channel.name} · 第 {page}{pages} 页"
    if rows:
        intro += "\n\n" + "\n\n".join(row_text(channel, row) for row in rows)
    else:
        intro += "\n没有找到记录。"
    return f"{intro}\n\n{STARLIGHT_ORIGIN}{channel.path}"


def list_args(args: list[str]) -> tuple[int, str, dict[str, str]]:
    filters = {}
    words = []
    page = 1
    for word in args:
        key, sep, value = word.replace("：", ":", 1).partition(":")
        if sep and key in {"页", "分类", "排序", "商店", "来源", "阶段"}:
            if not value:
                raise BuguError(f"请填写{key}")
            if key == "页":
                if not re.fullmatch(r"[0-9]{1,5}", value) or int(value) < 1:
                    raise BuguError("页码须为 1–99999")
                page = int(value)
            else:
                filters[key] = value
        else:
            words.append(word)
    if words and re.fullmatch(r"[0-9]{1,5}", words[-1]):
        if int(words[-1]) < 1:
            raise BuguError("页码须大于 0")
        page = int(words.pop())
    return page, " ".join(words), filters


async def read_channel(client: StarlightClient, channel: Channel, args: list[str]) -> str:
    page, query, filters = list_args(args)
    if channel.api == "habitats":
        return await habitats(client, channel, page, query)
    if channel.home == "ranking":
        return await rankings(client, channel, page, query, filters)
    params = {"page": page, "limit": PAGE_SIZE}
    if channel.kind:
        params["type"] = channel.kind
    if channel.home == "vegetable_price":
        params.update(sort="price", order="ASC" if filters.get("排序") == "最低" else "DESC")
    if channel.home == "activity":
        phase = filters.get("阶段", "")
        if not phase and query in channel.facets:
            phase, query = query, ""
        if phase:
            params["phase"] = channel.facets.get(phase, phase)
    if channel.kind in {"qa_help", "friend_request", "planet_share"}:
        if "分类" in filters:
            params["category"] = filters["分类"]
        if "排序" in filters:
            params["sort"] = SORTS.get(filters["排序"], "published_at")
            params["order"] = "DESC"
    if channel.home == "gelian_shop" and filters.get("商店") == "小栖地":
        params["habitat"] = "1"
    if channel.home == "invite" and filters.get("来源") == "用户":
        params["source"] = "user"
    if channel.home == "star_blueprint":
        query = filters.get("分类", query)
    if query and channel.query:
        if (
            channel.home in {"invite", "star_blueprint"}
            and query not in channel.facets
            and query not in channel.facets.values()
        ):
            raise BuguError(f"{channel.name}分类可选：{'、'.join(channel.facets)}")
        if channel.home == "planet_share" and not re.fullmatch(r"[0-9]{9}", query):
            raise BuguError("星球分享按 9 位游戏 UID 筛选")
        params[channel.query] = channel.facets.get(query, query)
    elif query:
        raise BuguError(f"{channel.name}支持翻页或按编号查看详情")
    data = object_data(await client.data(channel.api, **params))
    pagination = data.get("pagination") or {}
    return page_text(channel, rows_in(data), page, pagination.get("totalPages"))


async def read_detail(client: StarlightClient, channel: Channel, entry: str) -> str:
    if not channel.detail:
        raise BuguError(f"{channel.name}详情入口：{STARLIGHT_ORIGIN}{channel.path}")
    entry = record_id(entry)
    data = object_data(await client.data(f"{channel.api}/{entry}"))
    record = object_data(data.get("ticket", data))
    if channel.kind and record.get("type") != channel.kind:
        raise BuguError(f"这条记录不属于{channel.name}")
    lines = [f"星光小站 · {channel.name}", row_text(channel, record, details=True)]
    if channel.kind:
        extra = object_data(data.get("additional") or {})
        ai = extra.get("aiqa") or {}
        answer = plain(ai.get("answer"), 420)
        if answer:
            lines.append(f"站点 AI 回答\n{answer}")
        for reply in (objects(extra.get("answers")) + objects(extra.get("miyousheReplies")))[:4]:
            message = plain(first(reply, "content", "text"), 240)
            who = plain(first(reply, "author_name", "authorName", "nickname")) or "回复"
            if message:
                lines.append(f"{who}：{message}")
    for member in objects(record.get("members")):
        who = plain(first(member, "displayName", "nickname"))
        if who:
            lines.append(f"{'房主' if member.get('isHost') else '队员'} {who}")
    path = f"/ticket/{entry}" if channel.kind else channel.path
    return "\n\n".join((*lines, STARLIGHT_ORIGIN + path))


async def home_feed(client: StarlightClient) -> str:
    data = object_data(await client.data("home/feed"))
    sections = object_data(data.get("sections"))
    lines = ["星光小站 · 首页动态"]
    for key, channel in BY_HOME.items():
        section = sections.get(key) or {}
        items = objects(section.get("items"))
        if items:
            lines.append(
                f"{channel.name}（{section.get('total', len(items))}） · {title(items[0])}"
            )
        elif section.get("failed"):
            lines.append(f"{channel.name} · 暂时无法获取")
        else:
            lines.append(f"{channel.name} · 暂无记录")
    lines.append(STARLIGHT_ORIGIN)
    return "\n".join(lines)


async def habitats(client: StarlightClient, channel: Channel, page: int, query: str) -> str:
    data = object_data(await client.data("habitats"))
    if re.fullmatch(r"等级\s*[0-9]+", query):
        level = int(query.replace("等级", ""))
        match = next(
            (item for item in objects(data.get("levels")) if item.get("level") == level), {}
        )
        rows = objects(match.get("items"))
    else:
        rows = objects(data.get("plots"))
        rows = [
            plot
            for plot in rows
            if not query
            or query
            in " ".join(
                (
                    plain(plot.get("name")),
                    plain(plot.get("neighbor")),
                    *(title(item) for item in objects(plot.get("items"))),
                )
            )
        ]
    start = (page - 1) * PAGE_SIZE
    heading = f"星光小站 · 小栖地 · 第 {page} 页"
    notice = plain(data.get("notice"), 160)
    lines = ["\n".join(filter(None, (heading, notice)))]
    for plot in rows[start : start + PAGE_SIZE]:
        items = objects(plot.get("items"))
        if items:
            caption = " · ".join(
                filter(None, [title(plot), plain(plot.get("neighbor")), plain(plot.get("note"))])
            )
            lines.append(f"小栖地 · {caption}")
        for item in (items or [plot])[:12]:
            shop = item.get("shop") or {}
            count = shop.get("count")
            stock = f" · 格连在售 {count} 条" if count else ""
            source = plain(item.get("source"))
            notes = plain(item.get("note"))
            listings = [plain(listing.get("uid")) for listing in objects(shop.get("listings"))]
            sellers = (
                " · UID " + "、".join(dict.fromkeys(filter(None, listings)))
                if any(listings)
                else ""
            )
            lines.append(
                " · ".join(
                    filter(
                        None,
                        [title(item), f"×{plain(item.get('quantity')) or '1'}", source, notes],
                    )
                )
                + stock
                + sellers
            )
        if len(items) > 12:
            lines.append(f"  还有 {len(items) - 12} 件家具，完整清单见网页。")
    if start >= len(rows):
        lines.append("没有找到小栖地或家具。")
    lines.append(STARLIGHT_ORIGIN + channel.path)
    return "\n\n".join(filter(None, lines))


async def rankings(
    client: StarlightClient, channel: Channel, page: int, query: str, filters: dict
) -> str:
    start = (page - 1) * PAGE_SIZE
    if query == "最新":
        data = object_data(await client.data("rankings/latest", offset=start, limit=PAGE_SIZE))
        return page_text(channel, rows_in(data), page, None)
    query = query or filters.get("分类", "")
    if not query:
        data = object_data(await client.data("rankings", page=page, limit=PAGE_SIZE))
        return page_text(
            channel, rows_in(data), page, (data.get("pagination") or {}).get("totalPages")
        )
    raw_category = RANK_TYPES.get(query)
    data = object_data(
        await client.data(
            "rankings/creatures", **({"category": raw_category} if raw_category else {})
        )
    )
    entries = [item for category in data.values() for item in objects(category)]
    matched = [
        item
        for item in entries
        if query in RANK_TYPES
        or query.casefold()
        in (f"{item.get('name', '')} {item.get('id', '')} {item.get('code', '')}".casefold())
    ]
    exact = [
        item for item in matched if query in (item.get("name"), item.get("id"), item.get("code"))
    ]
    if len(exact or matched) == 1:
        creature = (exact or matched)[0]
        sort = "captures" if filters.get("排序") == "次数" else "size"
        detail = object_data(
            await client.data(
                f"rankings/creature/{record_id(creature['id'])}",
                offset=start,
                limit=PAGE_SIZE,
                sort=sort,
            )
        )
        return (
            f"{title(creature)} · {'捕获次数' if sort == 'captures' else '体型'}排行\n"
            + page_text(channel, rows_in(detail), page, None)
        )
    return page_text(
        channel,
        matched[start : start + PAGE_SIZE],
        page,
        (len(matched) + PAGE_SIZE - 1) // PAGE_SIZE,
    )
