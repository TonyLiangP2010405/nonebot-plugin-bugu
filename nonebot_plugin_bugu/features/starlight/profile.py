"""机器人侧的收藏、浏览历史、好友簿与发布模板。"""

from __future__ import annotations

import re

from ...api import BuguError
from .actions import PUBLISH_USAGE, CommunityActions, publish_key, require_text
from .catalog import BY_NAME, Channel, record_id


class Profile:
    def __init__(self, actions: CommunityActions) -> None:
        self.actions = actions

    async def viewed(self, channel: Channel, entry: str) -> None:
        rows = await self.actions.get("history", [])
        entry = record_id(entry)
        item = {"channel": channel.name, "id": entry}
        await self.actions.set("history", [item, *(row for row in rows if row != item)][:30])

    async def run(self, name: str, raw: str) -> str:
        verb, _, arg = raw.partition(" ")
        if name == "历史":
            if verb == "清空":
                await self.actions.set("history", [])
                return "已清空浏览历史。"
            rows = await self.actions.get("history", [])
            return self.record_list("最近浏览", rows)
        if name == "收藏":
            return await self.favorites(verb, arg)
        if name == "好友簿":
            return await self.friends(verb, arg)
        return await self.templates(verb, arg)

    @staticmethod
    def record_list(name: str, rows: list) -> str:
        lines = [f"{row['channel']} 详情 {row['id']}" for row in rows[:20]]
        return "\n".join([f"星光小站 · {name}", *(lines or ["暂无记录。"])])

    async def favorites(self, verb: str, arg: str) -> str:
        rows = await self.actions.get("favorites", [])
        if not verb or verb == "列表":
            return self.record_list("我的收藏", rows)
        label, _, entry = arg.partition(" ")
        channel = BY_NAME.get(label)
        if verb not in {"添加", "删除"} or channel is None or not channel.detail:
            raise BuguError("用法：收藏 添加/删除 频道 记录编号")
        item = {"channel": channel.name, "id": record_id(entry)}
        rows = [row for row in rows if row != item]
        if verb == "添加":
            rows.insert(0, item)
        await self.actions.set("favorites", rows[:100])
        return "已收藏。" if verb == "添加" else "已移除收藏。"

    async def friends(self, verb: str, arg: str) -> str:
        rows = await self.actions.get("friends", {})
        if not verb or verb == "列表":
            lines = [
                " · ".join(
                    filter(
                        None,
                        [
                            name,
                            row["uid"],
                            row["starCode"] or "无星空码",
                            row.get("note"),
                        ],
                    )
                )
                for name, row in list(rows.items())[:25]
            ]
            return "\n".join(["星光小站 · 我的好友簿", *(lines or ["暂无记录。"])])
        if verb == "删除":
            if arg not in rows:
                raise BuguError("好友簿没有这个昵称")
            del rows[arg]
            await self.actions.set("friends", rows)
            return "已从好友簿移除。"
        parts = arg.split(maxsplit=3)
        if verb != "添加" or len(parts) < 3:
            raise BuguError("用法：好友簿 添加 昵称 9位游戏UID 星空码 [备注]，无星空码可填 -")
        name, uid, code = parts[:3]
        code = code.upper()
        if not re.fullmatch(r"[0-9]{9}", uid) or not re.fullmatch(r"-|[A-Z0-9]{8}", code):
            raise BuguError("游戏 UID 须为 9 位数字，星空码须为 8 位英文字母或数字")
        if name not in rows and len(rows) >= 100:
            raise BuguError("好友簿已满，可先删除一条记录")
        rows[require_text(name, "昵称", 15)] = {
            "uid": uid,
            "starCode": "" if code == "-" else code,
            "note": parts[3][:150] if len(parts) == 4 else "",
        }
        await self.actions.set("friends", rows)
        return "已保存好友，信息只保存在机器人侧的私人好友簿。"

    async def templates(self, verb: str, arg: str) -> str:
        rows = await self.actions.get("templates", {})
        if not verb or verb == "列表":
            return "\n".join(
                [
                    "星光小站 · 发布模板",
                    *(
                        [f"{name} · {row['channel']}" for name, row in list(rows.items())[:25]]
                        or ["暂无模板。"]
                    ),
                ]
            )
        if verb in {"使用", "删除"}:
            row = rows.get(arg)
            if not row:
                raise BuguError("没有这个模板")
            if verb == "使用":
                return f"{row['channel']} 发布 {row['payload']}"
            del rows[arg]
            await self.actions.set("templates", rows)
            return "已删除发布模板。"
        parts = arg.split(maxsplit=2)
        channel = BY_NAME.get(parts[1]) if len(parts) == 3 else None
        if verb != "保存" or channel is None or publish_key(channel) not in PUBLISH_USAGE:
            raise BuguError("用法：模板 保存 模板名 频道 发布参数")
        name = require_text(parts[0], "模板名", 20)
        if name not in rows and len(rows) >= 30:
            raise BuguError("发布模板已满，可先删除旧模板")
        rows[name] = {"channel": channel.name, "payload": require_text(parts[2], "发布参数", 1800)}
        await self.actions.set("templates", rows)
        return "已保存模板。使用模板会回复填好的命令，确认内容后可直接复制发送。"
