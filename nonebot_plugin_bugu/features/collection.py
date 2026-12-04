"""收集进度的命令逻辑。

三类进度：星海物种 / 鲜花 / 菜谱。进度存在 bot 本地（按 QQ 号），
和站点账号无关——站点同步要邮箱密码，插件不保存用户密码。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from ..collection import KIND_FLOWER, KIND_LABELS, KIND_RECIPE, KIND_STARSEA
from .common import Reply, ReplyEnv, usage

# 命令里用的类型前缀（比 KIND_LABELS 短，方便手打）
KIND_HINTS = {KIND_STARSEA: "星海", KIND_FLOWER: "鲜花", KIND_RECIPE: "菜谱"}


@dataclass
class Candidate:
    kind: str
    key: str
    label: str
    detail: str = ""


async def _candidates(env: ReplyEnv, text: str, hint: str = "") -> List[Candidate]:
    """在三个图鉴里找这个名字，返回所有可能的条目（精确优先）。"""
    out: List[Candidate] = []
    want_starsea = hint in {"", "星海", "物种", "采集"}
    want_flower = hint in {"", "鲜花", "花"}
    want_recipe = hint in {"", "菜谱", "料理"}

    if want_starsea:
        data = await env.client.get_starsea()
        exact = [
            sp for sp in data.species.values() if text in (sp.name, sp.display_name)
        ] or [sp for sp in data.species.values() if text in sp.label]
        for species in exact:
            out.append(
                Candidate(
                    KIND_STARSEA,
                    str(species.id),
                    species.label,
                    f"{species.kind_name} · {species.grade or '?'}",
                )
            )

    if want_flower:
        book = await env.client.get_flowers()
        exact = [f for f in book.flowers if f.name == text] or [
            f for f in book.flowers if text in f.name
        ]
        for flower in exact:
            out.append(
                Candidate(
                    KIND_FLOWER,
                    flower.name,
                    flower.name,
                    f"{flower.species} · {flower.grade or '?'}",
                )
            )

    if want_recipe:
        book = await env.client.get_recipes()
        exact = [
            r
            for r in book.recipes
            if text in (r.display_name, r.number_text, str(r.number))
        ] or [r for r in book.recipes if text in r.display_name]
        for recipe in exact:
            out.append(
                Candidate(
                    KIND_RECIPE,
                    str(recipe.number),
                    recipe.display_name,
                    f"#{recipe.number_text}" + (f" · {recipe.type}" if recipe.type else ""),
                )
            )

    return out


async def overview_text(env: ReplyEnv) -> str:
    stars = await env.client.get_starsea()
    recipes = await env.client.get_recipes()
    flowers = await env.client.get_flowers()
    totals = env.collected_totals
    lines = [
        "收藏进度（只存在本机，按 QQ 号区分）",
        "",
        f"星海物种：{totals.get(KIND_STARSEA, 0)} / {len(stars.species)}",
        f"鲜花：{totals.get(KIND_FLOWER, 0)} / {len(flowers.flowers)}",
        f"菜谱：{totals.get(KIND_RECIPE, 0)} / {len(recipes.recipes)}",
        "",
        usage(
            "收藏 <名字> —— 标记 / 取消，例如 收藏 疆星步甲",
            "收藏 星海 —— 看每个点位的收集进度",
            "收藏 鲜花 —— 看每个品种的收集进度",
            "收藏 菜谱 —— 看各类菜谱的收集进度",
            "收藏 清空 —— 清空自己的进度",
        ),
    ]
    return "\n".join(lines)


async def starsea_progress_text(env: ReplyEnv) -> str:
    data = await env.client.get_starsea()
    collected = env.collected(KIND_STARSEA)
    total = len(data.species)
    done = sum(1 for sp in data.species.values() if str(sp.id) in collected)
    lines = [f"星海收集进度：{done} / {total}（按物种去重）", ""]
    for sea_map in data.maps:
        distinct: Dict[int, bool] = {}
        rows: List[Tuple[str, int, int]] = []
        for point in sea_map.ordered_points():
            species = data.species_of(point)
            if not species:
                continue
            point_done = 0
            for sp in species:
                got = str(sp.id) in collected
                distinct[sp.id] = distinct.get(sp.id, False) or got
                if got:
                    point_done += 1
            if point_done:
                rows.append((point.name, point_done, len(species)))
        map_done = sum(1 for got in distinct.values() if got)
        lines.append(f"【{sea_map.display_name}】已收 {map_done} / {len(distinct)} 种")
        for name, point_done, point_total in rows:
            lines.append(f"· {name} {point_done}/{point_total}")
        if not rows:
            lines.append("· （还没记录）")
    if done == 0:
        lines.append("")
        lines.append("还没记录任何物种，发「收藏 <物种名>」试试。")
    return "\n".join(lines)


async def flower_progress_text(env: ReplyEnv) -> str:
    book = await env.client.get_flowers()
    collected = env.collected(KIND_FLOWER)
    lines = [f"鲜花收集进度：{len(collected)} / {len(book.flowers)}", ""]
    for item in book.species:
        names = [flower.name for flower in book.flowers_of(item.name)]
        done = sum(1 for name in names if name in collected)
        lines.append(f"· {item.name} {done}/{len(names)}")
    return "\n".join(lines)


async def recipe_progress_text(env: ReplyEnv) -> str:
    book = await env.client.get_recipes()
    collected = env.collected(KIND_RECIPE)
    lines = [f"菜谱收集进度：{len(collected)} / {len(book.recipes)}", ""]
    by_type: Dict[str, Tuple[int, int]] = {}
    for recipe in book.recipes:
        key = recipe.type or "未分类"
        total, done = by_type.get(key, (0, 0))
        by_type[key] = (total + 1, done + (1 if str(recipe.number) in collected else 0))
    for key, (total, done) in by_type.items():
        lines.append(f"· {key} {done}/{total}")
    return "\n".join(lines)


def _choice_text(candidates: Sequence[Candidate], text: str) -> str:
    kinds = {candidate.kind for candidate in candidates}
    if len(kinds) > 1:
        lines = [f"「{text}」在多个图鉴里都有，按类型再发一次："]
        for candidate in candidates:
            hint = KIND_HINTS.get(candidate.kind, candidate.kind)
            label = KIND_LABELS.get(candidate.kind, candidate.kind)
            lines.append(f"· 收藏 {hint} {candidate.label}（{label} · {candidate.detail}）")
        return "\n".join(lines)

    label = KIND_LABELS.get(candidates[0].kind, candidates[0].kind)
    lines = [f"{label}里匹配到 {len(candidates)} 个条目，写全一点："]
    for candidate in candidates[:12]:
        lines.append(f"· {candidate.label}（{candidate.detail}）")
    return "\n".join(lines)


async def toggle_text(env: ReplyEnv, candidates: Sequence[Candidate], text: str) -> Reply:
    if not candidates:
        return f"没找到「{text}」。可以发「收藏 星海」「收藏 鲜花」「收藏 菜谱」先看看图鉴。"

    if len({candidate.kind for candidate in candidates}) > 1:
        return _choice_text(candidates, text)

    if len(candidates) > 1:
        exact = [candidate for candidate in candidates if candidate.label == text]
        if len(exact) != 1:
            return _choice_text(candidates, text)
        candidates = exact

    candidate = candidates[0]
    assert env.store is not None
    new_state = await env.store.toggle(env.user_id, candidate.kind, candidate.key)
    label = KIND_LABELS.get(candidate.kind, candidate.kind)
    mark = "✓ 已标记收集" if new_state else "✗ 已取消收集"
    done = env.collected_totals.get(candidate.kind, 0)
    return (
        f"{mark}：{candidate.label}（{label} · {candidate.detail}）\n"
        f"{label}进度：{done} / {await _kind_total(env, candidate.kind)}"
    )


async def _kind_total(env: ReplyEnv, kind: str) -> int:
    if kind == KIND_STARSEA:
        return len((await env.client.get_starsea()).species)
    if kind == KIND_FLOWER:
        return len((await env.client.get_flowers()).flowers)
    if kind == KIND_RECIPE:
        return len((await env.client.get_recipes()).recipes)
    return 0


async def reply_collection(arg: str, env: ReplyEnv) -> Reply:
    arg = (arg or "").strip()
    if not arg:
        return await overview_text(env)

    parts = arg.split(None, 1)
    head = parts[0]
    rest = parts[1].strip() if len(parts) > 1 else ""

    if not rest:
        if head in {"星海", "物种", "采集", "星海物种"}:
            return await starsea_progress_text(env)
        if head in {"鲜花", "花"}:
            return await flower_progress_text(env)
        if head in {"菜谱", "料理"}:
            return await recipe_progress_text(env)
        if head in {"清空", "重置"}:
            assert env.store is not None
            removed = await env.store.clear(env.user_id)
            return f"已清空你的收藏进度（共 {removed} 项）。"

    hint = ""
    text = arg
    if head in {"星海", "物种", "采集", "星海物种"} and rest:
        hint, text = "星海", rest
    elif head in {"鲜花", "花"} and rest:
        hint, text = "鲜花", rest
    elif head in {"菜谱", "料理"} and rest:
        hint, text = "菜谱", rest

    return await toggle_text(env, await _candidates(env, text, hint), text)
