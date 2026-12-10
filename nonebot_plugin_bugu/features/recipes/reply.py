"""菜谱的文字回复与命令逻辑。"""

from __future__ import annotations

import random
from difflib import get_close_matches
from typing import Dict, List, Sequence, Set, Tuple

from ...values import grade_text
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
from .data import Recipe, RecipeBook
from .render import render_recipe_card, render_recipe_catalog
from .search import (
    FILTER_LABELS,
    RecipeHit,
    filter_summary,
    list_by_filter,
    parse_query,
    search,
    split_sections,
)

# ------------------------------------------------------------------ 文案


def stats_text(book: RecipeBook) -> str:
    lines = [f"菜谱 · 共 {book.count} 道", ""]
    named = sum(bool(recipe.name and recipe.specified) for recipe in book.recipes)
    if named != book.count:
        lines.append(f"已知菜名 {named} 道 · {book.count - named} 个编号待确认")
    type_options = book.filters.get("type") or []
    if type_options:
        lines.append("按类型：" + "、".join(f"{o.value} {o.count}" for o in type_options))
    kitchen_options = book.filters.get("kitchen") or []
    if kitchen_options:
        lines.append("按厨具：" + "、".join(f"{o.value} {o.count}" for o in kitchen_options))
    lines.append("")
    lines.append(usage(
        "菜谱 列表 [类型 / 厨具 / 关键词] [页码] —— 翻目录，不知道菜名也能挑",
        "菜谱 <菜名 / 编号> —— 查看菜谱卡片",
        "菜谱查 <食材 / 菜名 / 类型 / 厨具> —— 搜索与筛选",
        "菜谱 随机 [条件] —— 随机看一道",
        "例：菜谱 列表 简单 / 菜谱 炒鲜蔬 / 菜谱查 煮锅 苹果",
    ))
    return "\n".join(lines)


def recipe_text(book: RecipeBook, recipe: Recipe) -> str:
    head = [f"【{recipe.display_name}】#{recipe.number_text}" + (f" · {recipe.type}" if recipe.type else "")]
    if recipe.level_text:
        head[0] += f" · {recipe.level_text}"

    meta = []
    if recipe.quality:
        meta.append(f"{grade_text(recipe.quality)}品质")
    if recipe.strength is not None:
        meta.append(f"力气 +{recipe.strength}")
    if recipe.cuisine:
        meta.append(recipe.cuisine)
    if meta:
        head.append(" · ".join(meta))

    if recipe.ingredients:
        names = []
        for ingredient in recipe.ingredients:
            label = ingredient.label
            if ingredient.quality in {"A", "S"} and not ingredient.placeholder:
                label = f"{grade_text(ingredient.quality)}品质{label}"
            names.append(label)
        head.append("食材：" + " × ".join(names))
    if recipe.kitchen is not None:
        head.append(f"厨具：{recipe.kitchen.name}")
    if recipe.buff is not None:
        effect = recipe.buff.label
        if recipe.buff.effect_raw:
            effect += f"（{recipe.buff.effect_raw}）"
        head.append(f"效果：{effect}")
    if recipe.food_tags:
        head.append("标签：" + "、".join(recipe.food_tags))
    if recipe.neighbor is not None:
        head.append(f"友邻料理：{recipe.neighbor.name}")
    if recipe.description:
        head.append(f"描述：{recipe.description}")
    for source in recipe.sources:
        head.append(f"获取途径：{source}")
    if recipe.incomplete_notice:
        head.append(recipe.incomplete_notice)
    return "\n".join(head)


def _hit_line(hit: RecipeHit) -> str:
    recipe = hit.recipe
    parts = [f"#{recipe.number_text}", recipe.display_name]
    if recipe.type:
        parts.append(recipe.type)
    if recipe.quality:
        parts.append(recipe.quality)
    if recipe.kitchen is not None and recipe.kitchen.specified:
        parts.append(recipe.kitchen.name)
    return " · ".join(parts)


def list_text(
    book: RecipeBook,
    hits: Sequence[RecipeHit],
    query: str,
    *,
    limit: int = 12,
) -> str:
    if not hits:
        return f"没找到和「{query}」有关的菜谱。"
    shown = list(hits[:limit])
    parsed = parse_query(book, query)
    title = "菜谱 · 搜索「" + query + "」"
    if parsed.filters:
        title += f"（{filter_summary(parsed.filters)}）"
    lines = [title, f"命中 {len(hits)} 道" + (f"，显示前 {len(shown)} 道" if len(hits) > len(shown) else "")]

    by_ingredient, rest = split_sections(hits, query)
    if len(parsed.keywords) == 1 and by_ingredient and rest:
        lines.append("")
        lines.append(f"可用「{parsed.keywords[0]}」烹饪：")
        for hit in by_ingredient[:limit]:
            lines.append(f"· {_hit_line(hit)}")
        lines.append("")
        lines.append(f"名称里有「{parsed.keywords[0]}」：")
        for hit in rest[:limit]:
            lines.append(f"· {_hit_line(hit)}")
    else:
        lines.append("")
        for hit in shown:
            lines.append(f"· {_hit_line(hit)}")

    lines.append("")
    lines.append(usage("菜谱 <菜名 / 编号> 查看详情"))
    return "\n".join(lines)


CATALOG_WORDS = ("列表", "目录", "浏览", "全部")
RANDOM_WORDS = ("随机", "随便", "来一个", "random")


def suggest_recipes(book: RecipeBook, text: str, limit: int = 5) -> List[str]:
    """没找到时给几个相近的菜名。"""
    names = [recipe.display_name for recipe in book.recipes]
    return get_close_matches(text, names, n=limit, cutoff=0.4)


def catalog_text(book: RecipeBook, spec: str = "", page: int = 1, per_page: int = 15) -> str:
    """分页目录：不知道菜名也能一页页翻，或按类型 / 厨具 / 关键词过滤。"""
    spec = (spec or "").strip()
    if spec:
        hits, _ = search(book, spec)
        pool = [hit.recipe for hit in hits]
        title = f"菜谱列表 · {spec}"
    else:
        pool = list(book.recipes)
        title = "菜谱列表"

    if not pool:
        suggestions = suggest_recipes(book, spec)
        lines = [f"没找到和「{spec}」有关的菜谱。"]
        if suggestions:
            lines.append("是不是在找：" + "、".join(suggestions))
        lines.append(usage("菜谱 列表 简单 看看有什么"))
        return "\n".join(lines)

    items, page, total = paginate(pool, page, per_page)
    lines = [f"{title} · 共 {len(pool)} 道（第 {page}/{total} 页）", ""]
    for recipe in items:
        tags = [recipe.type or "未分类"]
        if recipe.quality:
            tags.append(recipe.quality)
        if recipe.kitchen is not None and recipe.kitchen.specified:
            tags.append(recipe.kitchen.name)
        lines.append(f"#{recipe.number_text} {recipe.display_name} · " + " · ".join(tags))
    lines.append("")
    lines.append(page_footer(page, total, "菜谱 列表", spec))
    return "\n".join(lines)


async def catalog_reply(book: RecipeBook, spec: str, page: int, env: ReplyEnv) -> Reply:
    """菜谱目录的分页卡片（图片版，失败退回文字）。"""
    spec = (spec or "").strip()
    if spec:
        hits, _ = search(book, spec)
        pool = [hit.recipe for hit in hits]
    else:
        pool = list(book.recipes)
    if not pool:
        return catalog_text(book, spec, page)
    items, page, total = paginate(pool, page, 15)
    png = None
    if env.can_render:
        images = await env.client.get_images([recipe.dish for recipe in items if recipe.dish])
        png = await render_card(
            render_recipe_catalog,
            book,
            items,
            images,
            page=page,
            total_pages=total,
            total_items=len(pool),
            spec=spec,
            fonts=env.fonts,
            label="菜谱目录卡片",
        )
    return png if png is not None else catalog_text(book, spec, page)


def filter_text(book: RecipeBook, key: str, value: str, limit: int = 30) -> str:
    recipes = list_by_filter(book, key, value)
    label = FILTER_LABELS.get(key, key)
    lines = [f"菜谱 · {label}「{value}」共 {len(recipes)} 道", ""]
    for recipe in recipes[:limit]:
        lines.append(f"· #{recipe.number_text} {recipe.display_name}")
    if len(recipes) > limit:
        lines.append(f"…… 还有 {len(recipes) - limit} 道")
    lines.append("")
    lines.append(usage("菜谱 <菜名> 查看详情"))
    return "\n".join(lines)


def _dish_row(recipe: Recipe) -> CardSection:
    tags = " · ".join(filter(None, (
        recipe.type, recipe.quality, recipe.kitchen.name if recipe.kitchen else "",
    )))
    return CardSection(f"#{recipe.number_text} {recipe.display_name}", (tags,), icon_url=recipe.dish)


async def _search_list_reply(book: RecipeBook, hits: Sequence[RecipeHit], query: str, env: ReplyEnv) -> Reply:
    limit = env.config.bugu_search_limit
    fallback = list_text(book, hits, query, limit=limit)
    rows = []
    recipes = []
    parsed = parse_query(book, query)
    by_ingredient, rest = split_sections(hits, query)
    if len(parsed.keywords) == 1 and by_ingredient and rest:
        groups = ((f"可用「{parsed.keywords[0]}」烹饪", by_ingredient), (f"名称里有「{parsed.keywords[0]}」", rest))
    else:
        groups = (("", hits),)
    for label, group in groups:
        if label:
            rows.append(CardSection(label))
        for hit in group[:limit]:
            recipes.append(hit.recipe)
            rows.append(_dish_row(hit.recipe))
    return await illustrated_reply(
        env, "菜谱搜索", rows, fallback,
        subtitle=f"{query} · 命中 {len(hits)} 道" + (f" · 显示 {len(recipes)} 道" if len(hits) > len(recipes) else ""),
        copy_text="\n".join(f"#{recipe.number_text} {recipe.display_name}" for recipe in recipes),
        hint=usage("菜谱 <名称或编号>"),
    )


# ------------------------------------------------------------------ 出图


async def _recipe_reply(book: RecipeBook, recipe: Recipe, env: ReplyEnv) -> Reply:
    png = None
    if env.can_render:
        urls = [recipe.dish, recipe.kitchen.icon if recipe.kitchen else ""]
        urls.append(recipe.neighbor.icon if recipe.neighbor else "")
        urls.extend(icon for ing in recipe.ingredients for icon in ing.icons)
        images = await env.client.get_images(urls)
        png = await render_card(
            render_recipe_card,
            book,
            recipe,
            images,
            fonts=env.fonts,
            label="菜谱卡片",
        )
    return png if png is not None else recipe_text(book, recipe)


# ------------------------------------------------------------------ 命令


async def reply_recipes(arg: str, env: ReplyEnv) -> Reply:
    book = await env.client.get_recipes()
    arg = (arg or "").strip()
    if not arg:
        return stats_text(book)

    catalog_word = next((word for word in CATALOG_WORDS if arg.startswith(word)), "")
    if catalog_word:
        tokens, page = split_page(arg[len(catalog_word) :].split())
        return await catalog_reply(book, " ".join(tokens), page, env)

    random_word = next((word for word in RANDOM_WORDS if arg.startswith(word)), "")
    if random_word:
        spec = arg[len(random_word) :].strip()
        candidates = [hit.recipe for hit in search(book, spec)[0]] if spec else book.recipes
        pool = [recipe for recipe in candidates if recipe.name and recipe.specified]
        if not pool:
            return f"没找到符合「{spec}」的菜谱，换个条件试试。"
        return await _recipe_reply(book, random.choice(pool), env)

    exact = book.find_exact(arg)
    if exact is not None:
        return await _recipe_reply(book, exact, env)

    # 只给筛选条件（例如「煮锅」）就直接列这个分类
    parsed = parse_query(book, arg)
    if parsed.filters and not parsed.keywords:
        key, value = next(iter(parsed.filters.items()))
        chosen = next(iter(value))
        recipes = list_by_filter(book, key, chosen)
        return await illustrated_reply(
            env, "菜谱分类", [_dish_row(recipe) for recipe in recipes[:30]],
            filter_text(book, key, chosen), subtitle=f"{chosen} · 共 {len(recipes)} 道",
            copy_text="\n".join(f"#{recipe.number_text} {recipe.display_name}" for recipe in recipes[:30]),
            hint=usage("菜谱 <名称或编号>"),
        )

    hits, _ = search(book, arg)
    if len(hits) == 1:
        return await _recipe_reply(book, hits[0].recipe, env)
    if not hits:
        suggestions = suggest_recipes(book, arg)
        lines = [f"没找到和「{arg}」有关的菜谱。"]
        if suggestions:
            lines.append("是不是在找：" + "、".join(suggestions))
        lines.append(usage("菜谱 列表 简单 翻翻目录"))
        return "\n".join(lines)
    return await _search_list_reply(book, hits, arg, env)


async def reply_search(arg: str, env: ReplyEnv) -> Reply:
    arg = (arg or "").strip()
    if not arg:
        return usage(
            "菜谱查 <食材 / 菜名 / 类型 / 厨具 / 效果 / 特征>",
            "例：菜谱查 苹果",
            "　　：菜谱查 煮锅 苹果",
            "　　：菜谱查 秘制",
        )

    book = await env.client.get_recipes()
    hits, parsed = search(book, arg)
    if len(hits) == 1:
        return await _recipe_reply(book, hits[0].recipe, env)
    if not hits:
        suggestions = suggest_recipes(book, arg)
        lines = [f"没找到和「{arg}」有关的菜谱。"]
        if suggestions:
            lines.append("是不是在找：" + "、".join(suggestions))
        lines.append("可以按食材查（苹果 / 海鲜），或者按类型翻目录（菜谱 列表 简单）。")
        return "\n".join(lines)
    return await _search_list_reply(book, hits, arg, env)


def sections_for_query(book: RecipeBook, query: str) -> Tuple[List[Recipe], Dict[str, Set[str]]]:
    """调试 / 测试用：返回命中的菜谱与解析出的筛选条件。"""
    hits, parsed = search(book, query)
    return [hit.recipe for hit in hits], parsed.filters
