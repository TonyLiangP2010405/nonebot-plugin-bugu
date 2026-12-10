"""将聊天命令转换成星光小站的发布与互动操作。"""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from ...api import BuguError
from .api import StarlightClient
from .catalog import (
    BLUEPRINT_TYPES,
    CHINA_TIME,
    INVITE_TYPES,
    RANK_TYPES,
    Channel,
    first,
    object_data,
    objects,
    plain,
    record_id,
    safe_url,
)
from .state import StarlightState

IMAGE_LIMIT = 10 * 1024 * 1024
QQ_IMAGE_HOSTS = {"multimedia.nt.qq.com.cn", "gchat.qpic.cn", "c2cpicdw.qpic.cn", "offpic.qpic.cn"}
IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
INVITE_HOSTS = {"mhyurl.cn", "act.mihoyo.com", "www.miyoushe.com", "m.miyoushe.com"}
SUPPORT_TICKETS = {"qa_help", "friend_request"}
SHOP_TYPES = {"gelian_shop", "consignment", "wanted"}
GAMES = {"啊咪啦牌", "飞行棋", "街市转盘"}

PUBLISH_USAGE = {
    "vegetable_price": "作物 价格",
    "gelian_shop": "商品一 | 商品二",
    "consignment": "物品 数量 [备注]",
    "wanted": "物品 数量 [米游社原帖链接或编号]",
    "featured-flowers": "花名",
    "qa_help": "米游社原帖链接 [分类]",
    "friend_request": "米游社原帖链接 [分类]",
    "activity": "名称 | 开始时间 | 结束时间 | 链接或群号 | 详情 [| 主办者 | 奖励 | 报名开始 | 报名截止]",
    "planet_share": "名称 [| 简介]，附工坊导出的分享图；或填写 米游社 原帖链接",
    "ranking": "物种 | 鱼类/昆虫/海岸生物 | 尺寸 [| 捕获次数 | 幻彩]，附图鉴截图",
    "invite": "米游社邀请链接，或填写活动类型并附邀请码截图",
    "star_blueprint": "建筑/实用/音乐 | 标题 | 蓝图码 [| 简介]，附蓝图截图",
    "team_up": "玩法 人数 YYYY-MM-DDTHH:MM 标题",
}


def publish_key(channel: Channel) -> str:
    return channel.home or channel.api


def require_text(value: str, label: str, maximum: int) -> str:
    value = value.strip()
    if not 1 <= len(value) <= maximum:
        raise BuguError(f"{label}需要填写 1–{maximum} 个字")
    return value


def integer(value: str, label: str, low: int, high: int) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", value) or not low <= int(value) <= high:
        raise BuguError(f"{label}须为 {low}–{high} 的整数")
    return int(value)


def time_iso(value: str) -> str:
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if ":" not in value:
            raise ValueError
        return (result if result.tzinfo else result.replace(tzinfo=CHINA_TIME)).isoformat()
    except ValueError as exc:
        raise BuguError("时间格式为 YYYY-MM-DDTHH:MM，例如 2026-12-31T20:00") from exc


def post_parts(raw: str, count: int, maximum: int) -> list[str]:
    parts = [part.strip() for part in raw.replace("｜", "|").split("|")]
    if not count <= len(parts) <= maximum or any(not part for part in parts[:count]):
        raise BuguError("请按发布用法填写，用 | 分隔各项")
    return parts + [""] * (maximum - len(parts))


def post_id(url: str) -> str:
    if re.fullmatch(r"[0-9]{5,20}", url):
        return url
    if safe_url(url):
        parsed = urlsplit(url)
        if parsed.hostname in {"www.miyoushe.com", "m.miyoushe.com", "miyoushe.com"}:
            match = re.fullmatch(r"/[^/]+/article/([0-9]{5,20})/?", parsed.path)
            if match:
                return match[1]
    raise BuguError("请输入米游社原帖链接，例如 https://www.miyoushe.com/sr/article/75961996")


def image_url_allowed(url: str) -> bool:
    if not safe_url(url):
        return False
    parsed = urlsplit(url)
    try:
        return (
            parsed.scheme == "https"
            and parsed.hostname in QQ_IMAGE_HOSTS
            and parsed.port in {None, 443}
        )
    except ValueError:
        return False


class CommunityActions:
    def __init__(
        self,
        client: StarlightClient,
        state: StarlightState,
        account: str,
        images=(),
        *,
        chat: str = "private",
        videos=(),
    ) -> None:
        self.client = client
        self.state = state
        self.account = account
        self.images = images
        self.chat = chat
        self.videos = videos

    async def get(self, key: str, default=None):
        return await self.state.get(self.account, key, default)

    async def set(self, key: str, value) -> None:
        await self.state.set(self.account, key, value)

    async def token(self) -> str:
        return await self.state.token(self.account)

    async def bind(self, raw: str) -> str:
        if raw == "解绑":
            await self.state.delete(self.account, "binding")
            return "已清除机器人侧的星光小站发布资料。"
        if not raw:
            bound = await self.get("binding", {})
            if not bound:
                return "还没有发布资料。用法：绑定 游戏UID 星空码 [昵称]，没有星空码可填 -。"
            return f"游戏 UID {bound.get('uid')} · 星空码 {bound.get('starCode') or '未填'} · 昵称 {bound.get('nickname') or '未填'}"
        parts = raw.split(maxsplit=2)
        if len(parts) < 2 or not re.fullmatch(r"[0-9]{9}", parts[0]):
            raise BuguError("用法：绑定 9位游戏UID 8位星空码 [昵称]。没有星空码可填 -")
        code = parts[1].upper()
        if code != "-" and not re.fullmatch(r"[A-Z0-9]{8}", code):
            raise BuguError("星空码须为 8 位英文字母或数字")
        name = require_text(parts[2], "昵称", 15) if len(parts) > 2 else ""
        await self.set(
            "binding", {"uid": parts[0], "starCode": "" if code == "-" else code, "nickname": name}
        )
        return "已保存发布资料。发布时，游戏 UID、昵称和星空码可能在星光小站公开展示。"

    async def binding(self, *, code: bool = False) -> dict:
        binding = await self.get("binding", {})
        if not binding.get("uid") or (code and not binding.get("starCode")):
            raise BuguError(
                "请先私聊机器人，使用「星光 绑定」保存游戏 UID" + (" 和星空码" if code else "")
            )
        return binding

    async def remember(self, channel: Channel, data: dict) -> str:
        ids = await self.remember_batch(channel, [data])
        return ids[0] if ids else ""

    async def remember_batch(self, channel: Channel, records: list[dict]) -> list[str]:
        entries = {}
        for record in records:
            row_id = first(record, "ticketId", "id", "pendingId")
            if row_id:
                row_id = record_id(row_id)
                entries[f"post:{channel.name}:{row_id}"] = {
                    "id": row_id,
                    "channel": channel.name,
                    "ownerToken": record.get("ownerToken"),
                }
        await self.state.save_many(self.account, entries)
        return [item["id"] for item in entries.values()]

    async def my_posts(self) -> str:
        items = await self.state.publications(self.account)
        lines = [f"{item['channel']} · 编号 {item['id']}" for item in items[:20]]
        return "\n".join(["星光小站 · 本机器人保存的发布记录", *(lines or ["暂无记录。"])])

    async def image_files(self, *, maximum: int = 1, required: bool = True) -> list:
        if not self.images and required:
            raise BuguError("请在同一条命令里附上 QQ 图片")
        if len(self.images) > maximum:
            raise BuguError(f"最多附上 {maximum} 张图片")
        if not self.images:
            return []
        result = []
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as downloader:
            for index, url in enumerate(self.images):
                if not image_url_allowed(url):
                    raise BuguError("无法读取这张 QQ 图片，请重新发送图片或在小站网页上传")
                try:
                    async with downloader.stream("GET", url) as response:
                        response.raise_for_status()
                        media = response.headers.get("content-type", "").split(";")[0].lower()
                        if media not in IMAGE_TYPES:
                            raise BuguError("请发送 PNG、JPG、WebP 或 GIF 图片")
                        data = bytearray()
                        async for chunk in response.aiter_bytes():
                            if len(data) + len(chunk) > IMAGE_LIMIT:
                                raise BuguError("单张图片不能超过 10 MB")
                            data.extend(chunk)
                except httpx.HTTPError as exc:
                    raise BuguError("QQ 图片下载失败，请重新发送") from exc
                result.append(
                    (
                        "image" if index == 0 else "extras",
                        (f"image{index}.{IMAGE_TYPES[media]}", bytes(data), media),
                    )
                )
        return result

    async def publish(self, channel: Channel, raw: str) -> str:
        key = publish_key(channel)
        if key not in PUBLISH_USAGE:
            raise BuguError(f"{channel.name}没有公开投稿入口")
        if not raw and not (key == "invite" and self.images):
            return f"{channel.name} 发布 {PUBLISH_USAGE[key]}"
        if key == "planet_share" and raw.startswith("米游社 "):
            response = await self.publish_ticket(key, raw.split(maxsplit=1)[1])
        elif key in {"star_blueprint", "planet_share", "invite", "ranking"}:
            response = await self.publish_media(key, raw, channel)
        elif key in SHOP_TYPES or key == "featured-flowers":
            response = await self.publish_market(key, raw)
        elif key == "vegetable_price" or key in SUPPORT_TICKETS:
            response = await self.publish_ticket(key, raw)
        elif key == "team_up":
            response = await self.publish_team(raw)
        else:
            response = await self.publish_activity(raw)
        data = object_data(response.get("data") or {})
        records = objects(data.get("items")) or objects(data.get("tokens")) or [data]
        ids = await self.remember_batch(channel, records)
        if key == "team_up" and ids and data.get("joinToken"):
            binding = await self.binding()
            await self.set(
                f"join:{ids[0]}", {"uid": binding["uid"], "joinToken": data["joinToken"]}
            )
        if data.get("pendingId"):
            pending = record_id(data["pendingId"])
            await self.set(f"pending:{pending}", True)
            code = plain(data.get("code"), 64)
            return (
                f"待米游社验证 · 编号 {pending}\n"
                f"验证码 {code}。请用原帖账号在原帖评论区回复这串验证码，然后发送「{channel.name} 查发布 {pending}」。"
            )
        note = "已提交，待站点审核" if key == "activity" else "星光小站已受理"
        if ids:
            note += "\n记录编号 " + "、".join(ids)
        return note

    async def publish_market(self, key: str, raw: str) -> dict:
        profile = await self.binding(code=True)
        token = await self.token()
        body = {
            "starCode": profile["starCode"],
            "authorName": profile["nickname"],
            "authorUid": profile["uid"],
            "authorClientToken": token,
        }
        if key == "featured-flowers":
            flower = require_text(raw, "花名", 30)
            return await self.client.request(
                "POST", key, body={"items": [{"flower": flower, "starCode": profile["starCode"]}]}
            )
        if key == "gelian_shop":
            items = [require_text(item, "商品名", 15) for item in re.split(r"[|｜]", raw)]
            if len(items) > 30:
                raise BuguError("一次最多发布 30 件商品")
            return await self.client.request(
                "POST", "shop/shop/items/batch", body={**body, "itemNames": items}
            )
        parts = raw.split(maxsplit=2)
        if len(parts) < 2:
            raise BuguError("用法：" + PUBLISH_USAGE[key])
        body["itemName"] = require_text(parts[0], "物品名", 15)
        body["itemCount"] = integer(parts[1], "数量", 1, 99)
        if key == "wanted":
            if len(parts) == 3:
                post_id(parts[2])
                body["miyoushePost"] = parts[2]
            body["clientToken"] = token
        elif len(parts) == 3:
            body["notes"] = require_text(parts[2], "备注", 100)
        return await self.client.request("POST", f"shop/{key}/items", body=body)

    async def publish_ticket(self, key: str, raw: str) -> dict:
        profile = await self.binding()
        token = await self.token()
        common = {
            "type": key,
            "authorName": profile["nickname"],
            "starCode": profile["starCode"],
            "gameUid": profile["uid"],
            "authorClientToken": token,
        }
        if key == "vegetable_price":
            parts = raw.split()
            if len(parts) != 2:
                raise BuguError("用法：菜价 发布 作物 价格")
            crop, value = parts
            crops = await self.client.data("admin/vegetable-preset/public")
            if not isinstance(crops, list) or crop not in crops:
                if not isinstance(crops, list):
                    raise BuguError("暂时无法读取今日作物")
                raise BuguError("今天收集的作物：" + "、".join(crops))
            return await self.client.request(
                "POST",
                "tickets",
                body={
                    **common,
                    "title": f"{crop}价格分享",
                    "content": f"UID: {profile['uid']}",
                    "additionalData": {
                        "cropName": crop,
                        "price": integer(value, "菜价", 1, 99999),
                        "unit": "碎钱",
                    },
                },
            )
        url, _, category = raw.partition(" ")
        article = post_id(url)
        if not safe_url(url):
            url = f"https://www.miyoushe.com/sr/article/{article}"
        return await self.client.request(
            "POST",
            "tickets/pending",
            body={
                **common,
                "title": "",
                "content": "",
                "miyoushePostId": article,
                "miyoushePostUrl": url,
                "additionalData": {"category": category.strip() or key, "images": []},
                "isPinned": False,
            },
        )

    async def publish_team(self, raw: str) -> dict:
        parts = raw.split(maxsplit=3)
        if len(parts) != 4 or parts[0] not in GAMES:
            raise BuguError("用法：组队 发布 啊咪啦牌/飞行棋/街市转盘 人数 YYYY-MM-DDTHH:MM 标题")
        game, count, time, name = parts
        start = time_iso(time)
        if datetime.fromisoformat(start) <= datetime.now(CHINA_TIME):
            raise BuguError("组队开始时间须在未来")
        return await self.client.request(
            "POST",
            "team-up",
            body={
                **await self.binding(code=True),
                "title": require_text(name, "组队标题", 40),
                "game": game,
                "maxPlayers": integer(count, "人数", 2, 8),
                "startAt": start,
            },
        )

    async def publish_activity(self, raw: str) -> dict:
        name, start, end, link, detail, organizer, reward, signup_start, signup_end = post_parts(
            raw, 5, 9
        )
        start, end = time_iso(start), time_iso(end)
        link_type = "group" if re.fullmatch(r"[0-9]{5,12}", link) else "url"
        if datetime.fromisoformat(start) >= datetime.fromisoformat(end):
            raise BuguError("活动结束时间须晚于开始时间")
        if link_type == "url" and not safe_url(link):
            raise BuguError("请填写活动链接或 QQ 群号")
        body = {
            "title": require_text(name, "活动名", 60),
            "link_type": link_type,
            "link": link,
            "organizer": organizer,
            "author_name": (await self.get("binding", {})).get("nickname", ""),
            "detail": detail,
            "reward": reward,
            "start_at": start,
            "end_at": end,
        }
        if signup_start:
            body["signup_start_at"] = time_iso(signup_start)
        if signup_end:
            body["signup_end_at"] = time_iso(signup_end)
        if (
            signup_start
            and signup_end
            and datetime.fromisoformat(body["signup_start_at"])
            >= datetime.fromisoformat(body["signup_end_at"])
        ):
            raise BuguError("报名截止时间须晚于报名开始时间")
        if self.images:
            image = await self.client.request(
                "POST", "activities/upload-image", files=await self.image_files()
            )
            body["image_url"] = object_data(image.get("data")).get("imageUrl", "")
        return await self.client.request("POST", "activities", body=body)

    async def publish_media(self, key: str, raw: str, channel: Channel) -> dict:
        profile = await self.get("binding", {})
        if key == "invite":
            if raw and not safe_url(raw):
                if raw not in INVITE_TYPES or not self.images:
                    raise BuguError("请填写米游社邀请链接，或附邀请码截图及活动名称")
                form = {"activity": INVITE_TYPES[raw]}
            else:
                if raw and urlsplit(raw).hostname not in INVITE_HOSTS:
                    raise BuguError("请使用米游社或米哈游活动页生成的邀请链接")
                form = {"url": raw} if raw else {}
            if self.images and not raw:
                raise BuguError("请在截图旁注明邀请码活动：星愿礼、杏鲍菇或好星友")
            files = await self.image_files(required=not raw)
            # 无截图时站点仍要求 multipart。
            if not files:
                files = [(name, (None, value)) for name, value in form.items()]
                form = {}
            return await self.client.request("POST", channel.api, form=form, files=files)
        if key == "star_blueprint":
            category, name, code, description = post_parts(raw, 3, 4)
            if category not in BLUEPRINT_TYPES:
                raise BuguError("请选择建筑、实用或音乐蓝图")
            form = {
                "title": require_text(name, "标题", 60),
                "blueprintCode": require_text(code, "蓝图码", 64),
                "description": description,
                "category": BLUEPRINT_TYPES[category],
                "authorName": profile.get("nickname", ""),
            }
            return await self.client.request(
                "POST", channel.api, form=form, files=await self.image_files(), timeout=90
            )
        if key == "planet_share":
            name, description = post_parts(raw, 1, 2)
            form = {
                "title": require_text(name, "星球名", 60),
                "description": description,
                "uploader_name": profile.get("nickname", ""),
                "uploader_uid": profile.get("uid", ""),
            }
            return await self.client.request(
                "POST", channel.api, form=form, files=await self.image_files(maximum=5), timeout=120
            )
        species, category, size, captures, iridescent = post_parts(raw, 3, 5)
        if (
            category not in RANK_TYPES
            or not re.fullmatch(r"[0-9]{1,5}(\.[0-9]{1,2})?", size)
            or float(size) <= 0
        ):
            raise BuguError("请选择有效分类，尺寸须为大于 0 的数字，最多两位小数")
        profile = await self.binding()
        require_text(species, "生物名", 40)
        count = integer(captures or "1", "捕获次数", 1, 999999)
        image = object_data(
            (
                await self.client.request(
                    "POST", "rankings/upload-image", files=await self.image_files(), timeout=60
                )
            ).get("data")
        )
        if not image.get("imageUrl"):
            raise BuguError("站点未返回已上传的截图")
        ocr = image.get("ocr") or {}
        details = {
            "itemName": species,
            "itemCategory": "海岸生物" if category == "海洋生物" else category,
            "sizeValue": float(size),
            "unit": "厘",
            "captureCount": count,
            "imageUrl": image["imageUrl"],
            "isIridescent": iridescent == "幻彩",
            "codexImageUrl": image.get("codexImageUrl"),
        }
        for field, source in (
            ("codexCode", "code"),
            ("codexSize", "size"),
            ("codexPoints", "points"),
            ("codexRarity", "rarity"),
        ):
            if ocr.get(source) is not None:
                details[field] = ocr[source]
        return await self.client.request(
            "POST",
            "tickets",
            body={
                "type": "ranking",
                "title": f"{species} - {size}厘",
                "content": f"UID: {profile['uid']}",
                "authorName": profile["nickname"] or "匿名用户",
                "additionalData": details,
                "authorClientToken": await self.token(),
            },
        )

    async def interact(self, channel: Channel, verb: str, raw: str) -> str:
        entry, _, extra = raw.partition(" ")
        entry = record_id(entry)
        key = publish_key(channel)
        path = f"{channel.api}/{entry}"
        body = {}
        method = "POST"
        if verb == "查发布" and key in SUPPORT_TICKETS | {"planet_share"}:
            if not await self.get(f"pending:{entry}"):
                raise BuguError("没有由你在此机器人发起的发布")
            result = await self.client.request(
                "GET",
                f"tickets/pending/{entry}/check",
                params={"authorClientToken": await self.token()},
            )
            data = object_data(result.get("data") or {})
            posted = ""
            if data.get("status") == "published" and data.get("ticketId"):
                pending = await self.get(f"post:{channel.name}:{entry}", {})
                posted = await self.remember(
                    channel,
                    {**data, "ownerToken": data.get("ownerToken") or pending.get("ownerToken")},
                )
                await self.state.delete(self.account, f"post:{channel.name}:{entry}")
                await self.state.delete(self.account, f"pending:{entry}")
            message = (
                plain(result.get("message") or data.get("message") or data.get("status"))
                or "站点已返回发布状态"
            )
            return f"{message} · 记录编号 {posted}" if posted else message
        if verb in {"关单", "撤回"}:
            saved = await self.get(f"post:{channel.name}:{entry}", {})
            if not saved.get("ownerToken"):
                raise BuguError("找不到你在此机器人发布该记录的凭证")
            body["ownerToken"] = saved["ownerToken"]
            if key in SHOP_TYPES:
                path += "/close"
            elif key == "featured-flowers":
                path += "/delete"
            elif channel.api in {"tickets", "team-up"}:
                method = "DELETE"
            else:
                raise BuguError("该频道的撤回需要通过星光小站处理")
        elif verb == "加入" and key == "team_up":
            bind = await self.binding()
            response = await self.client.request(
                "POST", path + "/join", body={"uid": bind["uid"], "nickname": bind["nickname"]}
            )
            details = object_data(response.get("data") or {})
            await self.set(
                f"join:{entry}", {"uid": bind["uid"], "joinToken": details.get("joinToken", "")}
            )
            return "已加入组队。"
        elif verb == "退出" and key == "team_up":
            body = await self.get(f"join:{entry}", {})
            if not body:
                raise BuguError("没有找到你通过该机器人加入队伍的记录")
            saved = await self.get(f"post:{channel.name}:{entry}", {})
            if saved.get("ownerToken"):
                body["ownerToken"] = saved["ownerToken"]
            path += "/leave"
        elif verb == "回答" and key == "qa_help":
            profile = await self.get("binding", {})
            path += "/answers"
            body = {
                "content": require_text(extra, "回答", 800),
                "authorName": profile.get("nickname") or "匿名用户",
            }
        elif verb == "点赞" and key == "planet_share":
            path += "/like"
            body = {"uid": (await self.binding())["uid"]}
        elif verb == "点赞" and (key in SUPPORT_TICKETS or key == "vegetable_price"):
            path += "/like"
            body = {"likerToken": await self.token()}
        elif verb == "点赞" and key in SHOP_TYPES:
            kind = "shop" if key == "gelian_shop" else key
            path = f"shop/items/{kind}/{entry}/like"
            body = {"likerToken": await self.token()}
        elif verb == "复制" and key == "star_blueprint":
            data = object_data(await self.client.data(path))
            code = plain(data.get("blueprintCode"))
            if not code:
                raise BuguError("该蓝图没有分享码")
            await self.client.request("POST", path + "/copy")
            return code
        elif verb == "卖完" and key == "consignment":
            path += "/sold-out"
            body = {"clientToken": await self.token()}
        elif verb == "举报" and (key in SUPPORT_TICKETS or key in SHOP_TYPES):
            reason, _, description = extra.partition(" ")
            reason = require_text(reason, "举报分类", 30)
            ref = (
                {"ticketId": entry}
                if key in SUPPORT_TICKETS
                else {
                    "refType": "shop" if key == "gelian_shop" else key,
                    "refId": entry,
                }
            )
            path = "admin/reports"
            body = {
                **ref,
                "reason": reason,
                "category": reason,
                "description": description.strip()[:400],
                "reporterName": "匿名用户",
                "reporterToken": "rt_" + await self.token(),
            }
        elif verb == "报名" and key == "wanted":
            profile = await self.binding(code=True)
            path += "/offer"
            body = {
                "starCode": profile["starCode"],
                "uid": profile["uid"],
                "name": profile["nickname"],
                "note": extra.strip()[:100],
                "clientToken": await self.token(),
            }
        elif verb == "取消报名" and key == "wanted":
            path += "/offer/withdraw"
            body = {"clientToken": await self.token()}
        elif verb in {"报名名单", "接受"} and key == "wanted":
            saved = await self.get(f"post:{channel.name}:{entry}", {})
            if not saved.get("ownerToken"):
                raise BuguError("只有在此机器人发布该求购的人可操作")
            body = {"ownerToken": saved["ownerToken"]}
            if verb == "报名名单":
                data = object_data(
                    (await self.client.request("GET", path + "/offers", params=body)).get("data")
                )
                rows = objects(data.get("offers"))
                lines = [
                    f"{plain(row.get('id'))} · {plain(first(row, 'name', 'offer_name', 'uid'))} · {plain(row.get('status'))}"
                    for row in rows
                ]
                return "\n".join(lines) or "暂时无人报名。"
            path += "/claim"
            body["offerId"] = record_id(extra.strip())
        else:
            raise BuguError(f"{channel.name}没有这个聊天操作")
        response = await self.client.request(method, path, body=body)
        if verb in {"关单", "撤回"}:
            await self.state.delete(self.account, f"post:{channel.name}:{entry}")
        if verb == "退出" or (key == "team_up" and verb in {"关单", "撤回"}):
            await self.state.delete(self.account, f"join:{entry}")
        return plain(response.get("message"), 180) or "操作已完成。"

    async def ask(self, text: str) -> str:
        state_key = f"ai:{self.chat}"
        if text == "提示":
            data = object_data(await self.client.data("ai-qa/tips"))
            return "\n".join(plain(tip, 160) for tip in data.get("tips", []))
        if text == "清空":
            await self.state.delete(self.account, state_key)
            return "已清空对话。"
        word, _, rating = text.partition(" ")
        session = await self.get(state_key, {})
        if word == "反馈":
            if rating not in {"有用", "没答对"} or not session.get("conversation"):
                raise BuguError("回答后可用「问答 反馈 有用」或「问答 反馈 没答对」")
            await self.client.request(
                "POST",
                "ai-qa/feedback",
                body={
                    "conversationId": session["conversation"],
                    "rating": "up" if rating == "有用" else "down",
                },
            )
            return "已向星光小站提交反馈。"
        if not 2 <= len(text) <= 500:
            raise BuguError("请填写 2–500 字的星布谷地问题")
        session_id = session.get("id") or str(uuid4())
        history = session.get("history", [])
        data = object_data(
            (
                await self.client.request(
                    "POST",
                    "ai-qa/chat",
                    body={
                        "question": text,
                        "history": history,
                        "sessionId": session_id,
                    },
                    timeout=130,
                )
            ).get("data")
        )
        answer = plain(data.get("answer"), 1800)
        if not answer:
            raise BuguError("问答助手没有返回答案")
        await self.set(
            state_key,
            {
                "id": session_id,
                "conversation": data.get("conversationId"),
                "history": [
                    *history,
                    {"role": "user", "content": text},
                    {"role": "assistant", "content": data["answer"]},
                ][-8:],
            },
        )
        return f"星谷问答助手 · AI 生成\n{answer}"
