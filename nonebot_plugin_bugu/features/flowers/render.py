"""鲜花培育卡：一个品种的杂交配方表 + 全部花色图鉴。"""

from __future__ import annotations

import math
from typing import Dict, Optional

from ...draw import (
    CREAM,
    DIM,
    FAINT,
    TILE_BG,
    TYPE_CHIP_INK,
    YELLOW,
    Draw,
    bold_text,
    check_mark,
    chip,
    finish,
    fit_text,
    grade_color,
    icon_disc,
    open_image,
    require_pillow,
    resolve_fontset,
    text_width,
    wrap_text,
)
from ...fonts import FontSet
from .data import Flower, FlowerBook, FlowerRecipe

# 花色 → 展示色（站点 flowers.js 的 COLOR_HEX）
COLOR_HEX: Dict[str, str] = {
    "白色": "#FFFBD9",
    "黑色": "#212016",
    "红色": "#E94F4F",
    "橙色": "#EC6941",
    "黄色": "#EFC805",
    "绿色": "#60A66A",
    "青色": "#91C1E4",
    "蓝色": "#0069B7",
    "紫色": "#8957A1",
    "粉色": "#F1B5CB",
}


def _hex_rgb(value: str, default=(200, 200, 200)):
    text = (value or "").lstrip("#")
    if len(text) != 6:
        return default
    try:
        return tuple(int(text[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def _is_light(color) -> bool:
    r, g, b = (c / 255 for c in color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.62


def _draw_flower_node(
    canvas,
    draw: Draw,
    name: str,
    grade: str,
    icons: Dict[str, Optional[bytes]],
    cx: float,
    cy: float,
    radius: int,
    fonts: FontSet,
    name_width: int,
) -> None:
    icon = open_image(icons.get(name), "鲜花图标")
    icon_disc(
        canvas,
        draw,
        icon,
        cx,
        cy,
        radius,
        ring=grade_color(grade),
        fill=TILE_BG,
        placeholder="?",
        font=fonts.get(18, True),
        placeholder_fill=DIM,
    )
    if grade:
        bx, by = cx + radius * 0.66, cy + radius * 0.60
        draw.ellipse(
            [bx - 11, by - 11, bx + 11, by + 11],
            fill=grade_color(grade),
            outline=(11, 16, 36),
            width=2,
        )
        draw.text((bx, by), grade, font=fonts.get(13, True), fill=TYPE_CHIP_INK, anchor="mm")

    font = fonts.get(15)
    for i, line in enumerate(wrap_text(draw, name, font, name_width, max_lines=1)):
        draw.text((cx, cy + radius + 10 + i * 19), line, font=font, fill=CREAM, anchor="mt")


def _draw_recipe_row(
    canvas,
    draw: Draw,
    recipe: FlowerRecipe,
    icons: Dict[str, Optional[bytes]],
    grades: Dict[str, str],
    x: int,
    y: int,
    width: int,
    fonts: FontSet,
) -> int:
    """一行配方：父本1 × 父本2 → 产物。"""
    slot_w = (width - 130) // 3
    radius = 30
    c1 = x + slot_w // 2
    c2 = c1 + slot_w + 65
    c3 = c2 + slot_w + 65
    cy = y + radius + 4

    _draw_flower_node(canvas, draw, recipe.parent1, grades.get(recipe.parent1, ""), icons, c1, cy, radius, fonts, slot_w - 24)
    _draw_flower_node(canvas, draw, recipe.parent2, grades.get(recipe.parent2, ""), icons, c2, cy, radius, fonts, slot_w - 24)
    draw.text(((c1 + c2) / 2, cy), "×", font=fonts.get(22, True), fill=FAINT, anchor="mm")
    draw.text(((c2 + c3) / 2, cy), "→", font=fonts.get(22, True), fill=YELLOW, anchor="mm")
    _draw_flower_node(canvas, draw, recipe.result, recipe.grade, icons, c3, cy, radius, fonts, slot_w - 24)
    return 106


def _draw_tile(
    canvas,
    draw: Draw,
    flower: Flower,
    icon_bytes: Optional[bytes],
    cx: float,
    cy: float,
    radius: int,
    fonts: FontSet,
    *,
    done: bool = False,
) -> None:
    icon = open_image(icon_bytes, "鲜花图标")
    icon_disc(
        canvas,
        draw,
        icon,
        cx,
        cy,
        radius,
        ring=grade_color(flower.grade),
        fill=TILE_BG,
        placeholder=flower.grade or "?",
        font=fonts.get(24, True),
        placeholder_fill=grade_color(flower.grade),
    )
    if flower.grade:
        bx, by = cx + radius * 0.64, cy + radius * 0.58
        draw.ellipse(
            [bx - 11, by - 11, bx + 11, by + 11],
            fill=grade_color(flower.grade),
            outline=(11, 16, 36),
            width=2,
        )
        draw.text((bx, by), flower.grade, font=fonts.get(13, True), fill=TYPE_CHIP_INK, anchor="mm")

    if done:
        check_mark(draw, cx + radius * 0.72, cy - radius * 0.72, 11)

    font = fonts.get(15)
    for i, line in enumerate(wrap_text(draw, flower.name, font, radius * 3, max_lines=1)):
        draw.text((cx, cy + radius + 8 + i * 19), line, font=font, fill=CREAM, anchor="mt")

    if flower.color:
        color_name = flower.colors[0] if flower.colors else flower.color
        rgb = _hex_rgb(COLOR_HEX.get(color_name, ""), (158, 154, 139))
        text = fit_text(draw, flower.color, fonts.get(13), radius * 3)
        width = int(text_width(draw, text, fonts.get(13))) + 14
        top = cy + radius + 30
        draw.rounded_rectangle([cx - width / 2, top, cx + width / 2, top + 20], 10, fill=rgb)
        draw.text(
            (cx, top + 10),
            text,
            font=fonts.get(13),
            fill=(33, 32, 22) if _is_light(rgb) else (255, 255, 255),
            anchor="mm",
        )


def render_flower_card(
    book: FlowerBook,
    species: str,
    images: Dict[str, Optional[bytes]],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1040,
    collected: Optional[set] = None,
) -> bytes:
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 36
    flowers = book.flowers_of(species)
    recipes = book.recipes_of(species)
    area = book.area_of(species)
    columns = 6
    tile_w = (width - pad * 2) // columns
    tile_h = 138

    estimate = (
        pad
        + 90
        + 40
        + len(recipes) * 106
        + 80
        + math.ceil(max(1, len(flowers)) / columns) * tile_h
        + 220
    )
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    # ---- 标题
    title_font = font_set.get(40, True)
    bold_text(draw, (pad, pad), species, title_font, font_set)
    chip(
        draw,
        pad + text_width(draw, species, title_font) + 16,
        pad + 8,
        f"{len(flowers)} 种花色",
        font_set.get(16, True),
    )
    cursor = pad + 58
    meta = f"{len(recipes)} 条培育配方"
    if area:
        meta += f" · 产地 {area}"
    draw.text((pad, cursor), meta, font=font_set.get(17), fill=DIM)
    cursor += 30

    if book.is_star_seed(species):
        note = "该类型花种的基础花需通过星海探索获得其花株/花种"
    else:
        note = "C 等级的基础花可以野外采集，其余花色靠配方培育"
    draw.text((pad, cursor), note, font=font_set.get(15), fill=FAINT)
    cursor += 36

    # ---- 配方
    if recipes:
        bold_text(draw, (pad, cursor), "培育配方", font_set.get(20, True), font_set, fill=YELLOW)
        draw.text(
            (pad + text_width(draw, "培育配方", font_set.get(20, True)) + 10, cursor + 6),
            str(len(recipes)),
            font=font_set.get(14),
            fill=FAINT,
        )
        cursor += 36
        grades = {flower.name: flower.grade for flower in book.flowers}
        for recipe in recipes:
            _draw_recipe_row(
                content, draw, recipe, images, grades, pad, cursor, width - pad * 2, font_set
            )
            cursor += 106
        cursor += 18
    else:
        draw.text((pad, cursor), "这个品种暂时没有培育配方。", font=font_set.get(16), fill=DIM)
        cursor += 42

    # ---- 花色图鉴
    bold_text(draw, (pad, cursor), "全部花色", font_set.get(20, True), font_set, fill=YELLOW)
    draw.text(
        (pad + text_width(draw, "全部花色", font_set.get(20, True)) + 10, cursor + 6),
        str(len(flowers)),
        font=font_set.get(14),
        fill=FAINT,
    )
    cursor += 38

    for index, flower in enumerate(flowers):
        row, col = divmod(index, columns)
        cx = pad + col * tile_w + tile_w // 2
        cy = cursor + row * tile_h + 42
        _draw_tile(
            content,
            draw,
            flower,
            images.get(flower.name),
            cx,
            cy,
            38,
            font_set,
            done=bool(collected and flower.name in collected),
        )

    return finish(
        content,
        width,
        fonts=font_set,
        pad=pad,
        right_text=f"{len(flowers)} 种 · {len(recipes)} 配方",
    )
