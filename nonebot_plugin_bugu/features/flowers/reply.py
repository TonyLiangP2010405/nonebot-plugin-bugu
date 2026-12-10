"""鲜花培育的文字回复与命令逻辑。"""

from __future__ import annotations

from typing import List

from ...values import grade_text
from ..cards import CardSection
from ..common import Reply, ReplyEnv, illustrated_reply, render_card, usage
from .data import Flower, FlowerBook
from .render import render_flower_card


def list_text(book: FlowerBook) -> str:
    lines = [f"鲜花培育 · {len(book.species)} 个品种 / {len(book.flowers)} 种花色", ""]
    for item in book.species:
        area = book.area_of(item.name)
        suffix = f" · {area}" if area else ""
        lines.append(f"· {item.name}（{item.count} 种）{suffix}")
    lines.append("")
    lines.append(usage(
        "鲜花 <品种> —— 培育配方卡片，例如 鲜花 百合",
        "鲜花 <花名> —— 单朵花的配方与用途",
    ))
    return "\n".join(lines)


def species_text(book: FlowerBook, species: str) -> str:
    flowers = book.flowers_of(species)
    recipes = book.recipes_of(species)
    lines = [f"【{species}】{len(flowers)} 种花色 · {len(recipes)} 条配方"]
    area = book.area_of(species)
    if area:
        lines.append(f"产地：{area}")
    lines.append(book.growing_note(species))

    if recipes:
        lines.append("")
        lines.append("培育配方：")
        for recipe in recipes:
            lines.append(
                f"· {recipe.parent1} × {recipe.parent2} → {recipe.result}（{recipe.grade}）"
            )
            if recipe.result in book.parent_notes:
                lines.append(f"  {book.parent_notes[recipe.result]}")
    else:
        lines.append("培育配方待核实。")
    if flowers:
        lines.append("")
        lines.append("全部花色：")
        lines.append("、".join(f"{f.name}({f.grade})" if f.grade else f.name for f in flowers))
    return "\n".join(lines)


def flower_text(book: FlowerBook, flower: Flower) -> str:
    lines = [f"【{flower.name}】{flower.species}"]
    tags = []
    if flower.grade:
        tags.append(f"{grade_text(flower.grade)}品质")
    if flower.color:
        tags.append(flower.color)
    if flower.area:
        tags.append(flower.area)
    if tags:
        lines.append(" · ".join(tags))

    recipe = book.parent_recipe(flower.name)
    if recipe is not None:
        lines.append(f"培育：{recipe.parent1} × {recipe.parent2} → {recipe.result}")
        if flower.name in book.parent_notes:
            lines.append(book.parent_notes[flower.name])
    elif flower.grade == "C":
        lines.append(book.growing_note(flower.species))
    else:
        lines.append("培育亲本及获取途径待核实。")

    children = book.child_recipes(flower.name)
    if children:
        lines.append("用于培育：")
        for child in children:
            note = "（亲本待核实）" if child.result in book.parent_notes else ""
            if child.is_self_cross:
                lines.append(f"· {child.result}（{child.parent1} 自交）{note}")
            else:
                lines.append(f"· {child.parent1} × {child.parent2} → {child.result}{note}")
    return "\n".join(lines)


async def _species_reply(book: FlowerBook, species: str, env: ReplyEnv) -> Reply:
    png = None
    if env.can_render:
        url_map = {flower.name: flower.icon for flower in book.flowers_of(species)}
        fetched = await env.client.get_images(list(url_map.values()))
        png = await render_card(
            render_flower_card,
            book,
            species,
            {name: fetched.get(url) for name, url in url_map.items()},
            fonts=env.fonts,
            label="鲜花培育卡片",
        )
    return png if png is not None else species_text(book, species)


async def reply_flowers(arg: str, env: ReplyEnv) -> Reply:
    book = await env.client.get_flowers()
    arg = (arg or "").strip()
    if not arg:
        rows = []
        for species in book.species:
            sample = next((flower for flower in book.flowers_of(species.name) if flower.has_icon and flower.icon), None)
            info = [f"{species.count} 种花色", book.area_of(species.name)]
            if sample:
                info.append(f"图示 {sample.name}")
            rows.append(CardSection(species.name, tuple(filter(None, info)), icon_url=sample.icon if sample else ""))
        return await illustrated_reply(
            env, "鲜花培育", rows, list_text(book),
            subtitle=f"{len(book.species)} 个品种 · {len(book.flowers)} 种花色",
            hint=usage("鲜花 <品种或花名>"),
        )

    species = book.find_species(arg)
    if species is not None and species == arg:
        return await _species_reply(book, species, env)

    flower = book.find_flower(arg)
    if flower is not None:
        fallback = flower_text(book, flower)
        return await illustrated_reply(
            env, flower.name, [CardSection("", tuple(fallback.splitlines()[1:]), icon_url=flower.icon)],
            fallback, subtitle=flower.species, copy_text=flower.name,
        )

    if species is not None:
        # 模糊命中品种（例如只打了「百」）
        return await _species_reply(book, species, env)

    return (
        f"没找到「{arg}」这个品种或花名。\n"
        "现有品种：" + "、".join(item.name for item in book.species)
    )


def species_choices(book: FlowerBook) -> List[str]:
    return [item.name for item in book.species]
