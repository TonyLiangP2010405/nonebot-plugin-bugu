"""友邻备忘的文字回复与命令逻辑。"""

from __future__ import annotations

from typing import Dict, List

from ..common import Reply, ReplyEnv, render_card, usage
from .data import SECTION_LABELS, Neighbor, NeighborBook, NeighborEntry
from .render import render_neighbor_card

SECTION_ALIASES: Dict[str, str] = {
    "喜爱": "likes",
    "喜欢": "likes",
    "礼物": "likes",
    "好感": "goodwill",
    "反感": "dislikes",
    "讨厌": "dislikes",
    "关于": "about",
    "能力": "about",
    "介绍": "intro",
    "资料": "profile",
    "全部": "all",
}


def list_text(book: NeighborBook) -> str:
    if not book.neighbors:
        return "布谷工具箱还没有友邻资料。"
    lines = [f"友邻备忘 · {len(book.neighbors)} 位友邻", ""]
    for neighbor in book.neighbors:
        profile = neighbor.profile
        parts = [neighbor.name]
        if profile.origin:
            parts.append(profile.origin)
        if profile.job:
            parts.append(profile.job)
        if profile.birthday:
            parts.append(profile.birthday)
        if neighbor.source_note:
            parts.append("连接测试档案")
        lines.append("· " + " · ".join(parts))
    lines.append("")
    lines.append(usage("友邻 <名字> 查看档案，例如 友邻 云果"))
    return "\n".join(lines)


def profile_text(neighbor: Neighbor) -> str:
    profile = neighbor.profile
    head = [f"【{neighbor.name}】" + (" · ".join(p for p in (profile.origin, profile.job) if p))]
    meta = []
    if profile.birthday:
        meta.append(f"生日 {profile.birthday}")
    if profile.origin:
        meta.append(f"来源地 {profile.origin}")
    if meta:
        head.append(" · ".join(meta))
    if profile.intro_title:
        head.append(f"「{profile.intro_title}」")
    if profile.intro_text:
        head.append(profile.intro_text)
    if neighbor.source_note:
        head.append(neighbor.source_note)
    return "\n".join(head)


def entries_text(neighbor: Neighbor, section: str) -> str:
    profile = neighbor.profile
    label = SECTION_LABELS.get(section, section)
    entries: List[NeighborEntry] = profile.section(section)
    if not entries:
        return "\n".join(filter(None, (f"{neighbor.name} 的「{label}」还没有内容。", neighbor.source_note)))
    lines = [f"【{neighbor.name}】{label} {len(entries)} 条", ""]
    for entry in entries:
        lines.append(f"· {entry.name}")
        if entry.detail:
            for line in entry.detail.split("\n"):
                if line.strip():
                    lines.append(f"　{line.strip()}")
        if entry.ability:
            ability = entry.ability
            if entry.ability_text:
                ability += f"（{entry.ability_text}）"
            lines.append(f"　能力：{ability}")
    if neighbor.source_note:
        lines.extend(("", neighbor.source_note))
    return "\n".join(lines)


def intro_text(neighbor: Neighbor) -> str:
    profile = neighbor.profile
    lines = [f"【{neighbor.name}】介绍"]
    if profile.job:
        lines.append(f"职业：{profile.job}")
    if profile.intro_title:
        lines.append(f"「{profile.intro_title}」")
    if profile.intro_text:
        lines.append("")
        lines.extend(line for line in profile.intro_text.split("\n") if line.strip())
    if neighbor.source_note:
        lines.append(neighbor.source_note)
    return "\n".join(lines)


def all_text(neighbor: Neighbor) -> str:
    parts = [profile_text(neighbor), intro_text(neighbor)]
    for key in ("likes", "goodwill", "dislikes", "about"):
        parts.append(entries_text(neighbor, key))
    return "\n\n".join(parts)


async def _neighbor_reply(book: NeighborBook, neighbor: Neighbor, env: ReplyEnv) -> Reply:
    png = None
    if env.can_render:
        urls = [neighbor.portrait]
        for key in ("likes", "goodwill", "dislikes", "about"):
            urls.extend(entry.icon for entry in neighbor.profile.section(key) if entry.icon)
        images = await env.client.get_images(urls)
        png = await render_card(
            render_neighbor_card,
            book,
            neighbor,
            images,
            fonts=env.fonts,
            label="友邻档案卡",
        )
    return png if png is not None else profile_text(neighbor)


async def reply_neighbors(arg: str, env: ReplyEnv) -> Reply:
    book = await env.client.get_neighbors()
    arg = (arg or "").strip()
    if not arg:
        return list_text(book)

    parts = arg.split(None, 1)
    neighbor = book.find(parts[0])
    if neighbor is None:
        return (
            f"没找到「{parts[0]}」这位友邻。\n"
            f"现有：" + "、".join(n.name for n in book.neighbors)
        )

    section = ""
    if len(parts) > 1:
        section = SECTION_ALIASES.get(parts[1].strip(), "")

    if not section or section == "profile":
        return await _neighbor_reply(book, neighbor, env)
    if section == "intro":
        return intro_text(neighbor)
    if section == "all":
        return all_text(neighbor)
    return entries_text(neighbor, section)


def section_choices() -> List[str]:
    return list(SECTION_ALIASES.keys())
