"""站点订阅、通知与米游社订阅身份。"""

from __future__ import annotations

import re

from ...api import BuguError
from .actions import CommunityActions, integer, require_text
from .catalog import date_text, first, object_data, objects, plain, record_id, safe_url

SUBS = "subscriptions"
NOTICES = f"{SUBS}/notifications"
MIYO = f"{SUBS}/miyoushe/binding"
OPS = {">": "gt", "<": "lt", "=": "eq"}
INTENTS = {"求购": "want_buy", "售卖": "want_sell"}


def notification_text(row: dict) -> str:
    info = " · ".join(
        filter(
            None,
            [
                plain(row.get("title"), 90),
                plain(first(row, "body", "message", "content"), 200),
                date_text(row.get("createdAt")),
            ],
        )
    )
    url = safe_url(row.get("linkUrl"), relative=True)
    return "\n".join(filter(None, [info or "星光小站通知", url]))


class Subscriptions:
    def __init__(self, actions: CommunityActions) -> None:
        self.actions = actions
        self.client = actions.client

    async def request(self, method: str, path: str, **fields) -> dict:
        data = {"clientToken": await self.actions.token(), **fields}
        args = {"params" if method == "GET" else "body": data}
        return await self.client.request(method, path, **args)

    async def data(self, path: str, **fields) -> dict:
        return object_data((await self.request("GET", path, **fields)).get("data"))

    async def run(self, raw: str) -> str:
        verb, _, arg = raw.partition(" ")
        if not verb or verb == "列表":
            return await self.listing()
        if verb in ("菜价", "物品"):
            return await self.create(verb, arg)
        if verb == "推送":
            if arg not in {"开", "关"}:
                return "订阅 推送 开 / 关。开启后机器人会私聊发送新通知。"
            await self.actions.set("push", arg == "开")
            return "已开启 QQ 私聊通知。" if arg == "开" else "已关闭 QQ 私聊通知。"
        if verb == "通知":
            rows = await self.notifications()
            return (
                "\n\n".join(
                    (
                        "星光小站 · 最近通知",
                        *(
                            f"{'已读' if row.get('isRead') else '未读'} · 编号 {plain(row.get('id'))}\n{notification_text(row)}"
                            for row in rows[:6]
                        ),
                    )
                )
                if rows
                else "暂无订阅通知。"
            )
        if verb == "已读":
            path = f"{NOTICES}/read-all" if arg == "全部" else f"{NOTICES}/{record_id(arg)}/read"
            await self.request("POST", path)
            return "已标记为已读。"
        if verb in {"暂停", "恢复", "删除"}:
            path = f"{SUBS}/{record_id(arg)}"
            if verb == "删除":
                await self.request("DELETE", path)
            else:
                await self.request("PATCH", path, status="paused" if verb == "暂停" else "active")
            return f"已{verb}订阅。"
        if verb == "RSS":
            data = await self.data(SUBS)
            url = safe_url((data.get("subscriber") or {}).get("rssUrl"))
            return f"订阅 RSS（仅供自己使用）\n{url}" if url else "站点未返回 RSS 地址。"
        if verb == "米游社":
            return await self.miyoushe(arg)
        raise BuguError(
            "订阅支持：列表、菜价、物品、暂停、恢复、删除、推送、通知、已读、RSS、米游社"
        )

    async def listing(self) -> str:
        data = await self.data(SUBS)
        rows = objects(data.get("subscriptions"))
        lines = []
        for row in rows[:20]:
            if row.get("type") == "item":
                summary = f"{'售卖' if row.get('itemIntent') == 'want_sell' else '求购'} {plain(row.get('itemKeyword'))}"
            else:
                op = next((symbol for symbol, key in OPS.items() if key == row.get("operator")), "")
                summary = f"{plain(row.get('cropName'))} {op} {plain(row.get('targetPrice'))}"
                times = row.get("scheduleTimes")
                if isinstance(times, list) and times:
                    summary += " · " + "、".join(plain(time, 5) for time in times)
            status = "启用" if row.get("status") == "active" else "暂停"
            lines.append(f"{summary} · {status} · 编号 {plain(row.get('id'))}")
        push = "开启" if await self.actions.get("push") else "关闭"
        return "\n".join([f"星光小站 · 订阅 · QQ 私聊推送{push}", *(lines or ["还没有订阅。"])])

    async def create(self, item_type: str, arg: str) -> str:
        arg, sep, alert = arg.partition(" 通知:")
        if sep and alert not in {"米游社", "隐私"}:
            raise BuguError("米游社提醒可写「通知:米游社」或「通知:隐私」")
        settings = {
            "notifyBrowser": True,
            "notifyMiyoushe": bool(sep),
            "miyoushePrivacyMode": alert == "隐私",
        }
        if item_type == "物品":
            intent, _, name = arg.partition(" ")
            if intent not in INTENTS:
                raise BuguError("用法：订阅 物品 求购/售卖 物品名")
            settings.update(
                type="item",
                itemIntent=INTENTS[intent],
                itemKeyword=require_text(name, "物品名", 60),
            )
        else:
            parts = arg.split(maxsplit=3)
            if len(parts) < 3 or parts[1] not in OPS:
                raise BuguError("用法：订阅 菜价 作物 >/< /= 价格 [12:00,20:00]")
            name, sign, value = parts[:3]
            times = re.split(r"[,，]", parts[3]) if len(parts) == 4 else []
            if (
                any(not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", time) for time in times)
                or len(times) > 10
            ):
                raise BuguError("提醒时间须为 HH:MM，多个时间用逗号隔开")
            settings.update(
                type="vegetable_price",
                cropName=require_text(name, "作物名", 18),
                operator=OPS[sign],
                targetPrice=integer(value, "价格", 1, 99999),
                scheduleTimes=sorted(set(times)),
            )
        response = await self.request("POST", SUBS, **settings)
        return plain(response.get("message")) or "已创建订阅。"

    async def notifications(self) -> list[dict]:
        return objects((await self.data(NOTICES, limit=50)).get("notifications"))

    async def pending_push(self) -> list[dict]:
        seen = set(await self.actions.get("delivered", []))
        return [
            row
            for row in reversed(await self.notifications())
            if not row.get("isRead") and row.get("id") and row["id"] not in seen
        ][:6]

    async def record_push(self, rows: list[dict]) -> None:
        seen = await self.actions.get("delivered", [])
        await self.actions.set(
            "delivered", list(dict.fromkeys([*seen, *(row["id"] for row in rows)]))[-100:]
        )

    async def miyoushe(self, raw: str) -> str:
        verb, _, uid = raw.partition(" ")
        if not verb:
            data = await self.data(MIYO)
            if not data.get("bound"):
                return "未绑定。用法：订阅 米游社 绑定 米游社UID"
            return f"已绑定 {plain(data.get('nickname'))} · 米游社 UID {plain(data.get('uid'))}"
        if verb == "绑定":
            if not re.fullmatch(r"[0-9]{5,20}", uid):
                raise BuguError("请填写米游社 UID")
            data = object_data((await self.request("POST", f"{MIYO}/start", uid=uid)).get("data"))
            await self.actions.set("miyoushe_verification", record_id(data.get("id", "")))
            link = safe_url(data.get("postUrl"))
            return (
                f"请用该米游社账号到站点指定帖子回复验证码 {plain(data.get('code'), 64)}\n"
                f"{link}\n然后发送「订阅 米游社 验证」。"
            )
        if verb == "验证":
            check_id = await self.actions.get("miyoushe_verification")
            if not check_id:
                raise BuguError("请先发起米游社绑定")
            result = await self.request("POST", f"{MIYO}/check", verificationId=check_id)
            if (result.get("data") or {}).get("verified"):
                await self.actions.state.delete(self.actions.account, "miyoushe_verification")
                return "米游社绑定已验证。"
            return plain(result.get("message")) or "暂未验证通过，请确认已经回复验证码。"
        if verb == "解绑":
            await self.request("DELETE", MIYO)
            await self.actions.state.delete(self.actions.account, "miyoushe_verification")
            return "已解除订阅的米游社绑定。"
        raise BuguError("米游社订阅支持：绑定、验证、解绑")
