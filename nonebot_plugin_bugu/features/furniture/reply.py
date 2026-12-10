"""家具图鉴的文字回复与命令逻辑。"""

from __future__ import annotations

import random
from difflib import get_close_matches
from typing import List, Sequence

from ..cards import CardSection
from ..common import (
    Reply,
    ReplyEnv,
    illustrated_reply,
    page_footer,
    paginate,
    render_card,
    split_page,
    usage,
)
from .data import Furniture, FurnitureBook
from .render import render_furniture_card, render_furniture_catalog
from .search import search

CATALOG_WORDS = ("列表", "目录", "浏览", "全部")
RANDOM_WORDS = ("随机", "随便", "来一个", "random")


def _value(text: str) -> str:
    return text or "待核实"


def stats_text(book: FurnitureBook) -> str:
    lines = [f"家具图鉴 · 共 {book.count} 件", ""]
    categories = book.filter_options().get("category") or []
    if categories:
        lines.append("按分类：" + "、".join(f"{item.value} {item.count}" for item in categories))
    qualities = book.filter_options().get("quality") or []
    if qualities:
        lines.append("按品质：" + "、".join(f"{item.value} {item.count}" for item in qualities))
    lines.extend([
        "",
        usage(
            "家具 列表 [分类 / 品质 / 套组 / 关键词] [页码] —— 翻图鉴目录",
            "家具 <名称 / 编号> —— 查看家具详情",
            "家具查 <关键词 / 属性> —— 搜索与组合筛选",
            "家具 随机 [条件] —— 随机看一件",
            "例：家具 列表 起居 / 家具 花叶拼布沙发 / 家具查 木制 蓝色",
        ),
    ])
    return "\n".join(lines)


def furniture_text(item: Furniture) -> str:
    return "\n".join([
        f"【{item.name}】#{item.number_text}",
        f"分类：{_value(item.category)}",
        f"品质：{_value(item.quality)}",
        f"细分类型：{_value(item.sub_type)}",
        f"套组：{_value(item.series_name)}",
        f"描述：{_value(item.description)}",
        f"颜色：{'、'.join(item.colors) if item.colors else '待核实'}",
        f"材质：{'、'.join(item.materials) if item.materials else '待核实'}",
        f"获取途径：{_value(item.acquire_method)}",
    ])


def _hit_line(item: Furniture) -> str:
    attributes = [_value(item.category), _value(item.quality), _value(item.sub_type)]
    if item.series_name:
        attributes.append(item.series_name)
    return f"#{item.number_text} {item.name} · " + " · ".join(attributes)


def suggest_furniture(book: FurnitureBook, text: str, limit: int = 5) -> List[str]:
    return get_close_matches(text, [item.name for item in book.furniture], n=limit, cutoff=0.4)


def list_text(book: FurnitureBook, items: Sequence[Furniture], query: str, *, limit: int = 12) -> str:
    if not items:
        return _not_found_text(book, query)
    shown = list(items[:limit])
    lines = [
        f"家具 · 搜索「{query}」",
        f"命中 {len(items)} 件" + (f"，显示前 {len(shown)} 件" if len(items) > len(shown) else ""),
        "",
        *[f"· {_hit_line(item)}" for item in shown],
        "",
        usage("家具 <名称 / 编号> 查看详情"),
    ]
    return "\n".join(lines)


def _not_found_text(book: FurnitureBook, query: str) -> str:
    lines = [f"没找到和「{query}」有关的家具。"]
    suggestions = suggest_furniture(book, query)
    if suggestions:
        lines.append("是不是在找：" + "、".join(suggestions))
    lines.append(usage("家具 列表 翻翻目录"))
    return "\n".join(lines)


def catalog_text(book: FurnitureBook, spec: str = "", page: int = 1, per_page: int = 15) -> str:
    pool = search(book, spec) if spec else list(book.furniture)
    if not pool:
        return _not_found_text(book, spec)
    title = "家具目录" + (f" · {spec}" if spec else "")
    items, page, total = paginate(pool, page, per_page)
    lines = [f"{title} · 共 {len(pool)} 件（第 {page}/{total} 页）", ""]
    lines.extend(_hit_line(item) for item in items)
    lines.extend(["", page_footer(page, total, "家具 列表", spec)])
    return "\n".join(lines)


async def _furniture_reply(book: FurnitureBook, item: Furniture, env: ReplyEnv) -> Reply:
    png = None
    if env.can_render:
        images = await env.client.get_images([item.icon])
        png = await render_card(
            render_furniture_card,
            book,
            item,
            images,
            fonts=env.fonts,
            label="家具详情卡片",
        )
    return png if png is not None else furniture_text(item)


async def catalog_reply(book: FurnitureBook, spec: str, page: int, env: ReplyEnv) -> Reply:
    pool = search(book, spec) if spec else list(book.furniture)
    if not pool:
        return catalog_text(book, spec, page)
    items, page, total = paginate(pool, page, 15)
    png = None
    if env.can_render:
        images = await env.client.get_images([item.icon for item in items])
        png = await render_card(
            render_furniture_catalog,
            book,
            items,
            images,
            page=page,
            total_pages=total,
            total_items=len(pool),
            spec=spec,
            fonts=env.fonts,
            label="家具目录卡片",
        )
    return png if png is not None else catalog_text(book, spec, page)


async def _search_list_reply(book: FurnitureBook, items: Sequence[Furniture], query: str, env: ReplyEnv) -> Reply:
    limit = env.config.bugu_search_limit
    shown = items[:limit]
    rows = []
    for item in shown:
        name, _, tags = _hit_line(item).partition(" · ")
        rows.append(CardSection(name, (tags,), icon_url=item.icon))
    return await illustrated_reply(
        env, "家具搜索", rows, list_text(book, items, query, limit=limit),
        subtitle=f"{query} · 命中 {len(items)} 件" + (f" · 显示前 {limit} 件" if len(items) > limit else ""),
        copy_text="\n".join(f"#{item.number_text} {item.name}" for item in shown),
        hint=usage("家具 <名称或编号>"),
    )


async def reply_furniture(arg: str, env: ReplyEnv) -> Reply:
    book = await env.client.get_furniture()
    arg = (arg or "").strip()
    if not arg:
        return stats_text(book)

    catalog_word = next((word for word in CATALOG_WORDS if arg.startswith(word)), "")
    if catalog_word:
        tokens, page = split_page(arg[len(catalog_word):].split())
        return await catalog_reply(book, " ".join(tokens), page, env)

    random_word = next((word for word in RANDOM_WORDS if arg.startswith(word)), "")
    if random_word:
        spec = arg[len(random_word):].strip()
        pool = search(book, spec)
        if not pool:
            return f"没找到符合「{spec}」的家具，换个条件试试。"
        return await _furniture_reply(book, random.choice(pool), env)

    exact = book.find_exact(arg)
    if exact is not None:
        return await _furniture_reply(book, exact, env)

    hits = search(book, arg)
    if len(hits) == 1:
        return await _furniture_reply(book, hits[0], env)
    return await _search_list_reply(book, hits, arg, env)


async def reply_search(arg: str, env: ReplyEnv) -> Reply:
    arg = (arg or "").strip()
    if not arg:
        return usage(
            "家具查 <名称 / 分类 / 品质 / 细分类型 / 套组 / 材质 / 颜色>",
            "例：家具查 起居 蓝色",
            "　　家具查 木制",
        )
    book = await env.client.get_furniture()
    hits = search(book, arg)
    if len(hits) == 1:
        return await _furniture_reply(book, hits[0], env)
    return await _search_list_reply(book, hits, arg, env)
