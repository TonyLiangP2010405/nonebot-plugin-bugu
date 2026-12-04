"""菜谱卡片。

版式照站点详情页改：左边一张品质色菜图，右边菜名 / 编号 / 类型 / 等级，
下面是食材、厨具、标签行，最后是获取途径与描述。
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from ...draw import (
    BG_BOTTOM,
    CREAM,
    DIM,
    FAINT,
    LINE,
    TILE_BG,
    TYPE_CHIP_INK,
    YELLOW,
    Draw,
    bold_text,
    chip_row,
    draw_paragraph,
    finish,
    fit_text,
    flatten,
    icon_disc,
    open_image,
    require_pillow,
    resize,
    resolve_fontset,
    text_width,
    wrap_text,
)
from ...fonts import FontSet
from ...values import grade_text
from .data import Ingredient, Recipe, RecipeBook

QUALITY_PREFIX = {
    "S": ("金色", (198, 158, 58)),
    "A": ("紫色", (156, 134, 162)),
}
TIER_NUM = {"一阶": "1", "二阶": "2", "三阶": "3"}


def hex_to_rgb(value: str, default: Tuple[int, int, int] = (156, 194, 194)) -> Tuple[int, int, int]:
    text = (value or "").lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return default
    try:
        return tuple(int(text[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return default


def mix(color: Tuple[int, int, int], other: Tuple[int, int, int], ratio: float) -> Tuple[int, int, int]:
    return tuple(int(a + (b - a) * ratio) for a, b in zip(color, other))  # type: ignore[return-value]


def _section_title(draw: Draw, x: int, y: int, text: str, fonts: FontSet) -> int:
    bold_text(draw, (x, y), text, fonts.get(20, True), fonts, fill=YELLOW)
    return y + 34


def _draw_ingredient_row(
    canvas,
    draw: Draw,
    ingredient: Ingredient,
    x: int,
    y: int,
    images: Dict[str, Optional[bytes]],
    fonts: FontSet,
    slot_colors: Dict[str, Tuple[int, int, int]],
    row_height: int = 52,
) -> None:
    radius = 22
    cy = y + row_height // 2
    label_x = x + radius * 2 + 16

    if ingredient.is_pair:
        icons = [
            open_image(images.get(url), "食材图标") for url in ingredient.icons[:2]
        ]
        pill_w, pill_h = 92, 46
        draw.rounded_rectangle(
            [x, cy - pill_h // 2, x + pill_w, cy + pill_h // 2],
            pill_h // 2,
            fill=slot_colors.get(ingredient.quality, TILE_BG),
            outline=(120, 130, 160),
            width=2,
        )
        for index, icon in enumerate(icons):
            cx = x + 24 + index * 44
            if icon is not None:
                scale = 34 / max(1, max(icon.width, icon.height))
                scaled = resize(
                    icon, (max(1, round(icon.width * scale)), max(1, round(icon.height * scale)))
                )
                canvas.alpha_composite(
                    scaled, (round(cx - scaled.width / 2), round(cy - scaled.height / 2))
                )
        draw.text((x + 46, cy), "/", font=fonts.get(18, True), fill=DIM, anchor="mm")
        label_x = x + pill_w + 16
    else:
        icon = open_image(images.get(ingredient.icons[0]) if ingredient.icons else None, "食材图标")
        icon_disc(
            canvas,
            draw,
            icon,
            x + radius,
            cy,
            radius,
            ring=(110, 125, 160),
            fill=slot_colors.get(ingredient.quality, TILE_BG),
            placeholder="?",
            font=fonts.get(20, True),
            placeholder_fill=CREAM,
        )

    prefix = QUALITY_PREFIX.get(ingredient.quality)
    cursor_x = label_x
    label = ingredient.label
    if prefix and not ingredient.placeholder:
        word, color = prefix
        draw.text((cursor_x, cy), word, font=fonts.get(18), fill=color, anchor="lm")
        cursor_x += text_width(draw, word, fonts.get(18)) + 2
        label = "品质" + label
    draw.text(
        (cursor_x, cy),
        fit_text(draw, label, fonts.get(18), canvas.width - cursor_x - 40),
        font=fonts.get(18),
        fill=CREAM if not ingredient.placeholder else DIM,
        anchor="lm",
    )


def render_recipe_card(
    book: RecipeBook,
    recipe: Recipe,
    images: Dict[str, Optional[bytes]],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1000,
) -> bytes:
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 36
    art = 190
    quality = hex_to_rgb(recipe.panel_color, (156, 194, 194))

    ingredient_rows = 0 if recipe.is_miracle else len(recipe.ingredients)
    estimate = pad + art + 30 + 40 + ingredient_rows * 52 + 60 + 120 + 300 + 200
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    # ---- 左侧菜图
    draw.rounded_rectangle(
        [pad, pad, pad + art, pad + art],
        18,
        fill=mix(quality, BG_BOTTOM, 0.78),
        outline=quality,
        width=3,
    )
    dish = open_image(images.get(recipe.dish) if recipe.dish else None, "菜品图")
    if dish is not None:
        box = art - 34
        scale = min(box / dish.width, box / dish.height)
        dish = resize(dish, (max(1, round(dish.width * scale)), max(1, round(dish.height * scale))))
        content.alpha_composite(
            dish, (pad + (art - dish.width) // 2, pad + (art - dish.height) // 2)
        )
    else:
        draw.text(
            (pad + art / 2, pad + art / 2),
            "？？？" if recipe.incomplete else "菜",
            font=font_set.get(40, True),
            fill=DIM,
            anchor="mm",
        )

    avatar = open_image(images.get(recipe.neighbor.icon) if recipe.neighbor else None, "友邻头像")
    if avatar is not None:
        cx, cy, r = pad + art - 8, pad + art - 8, 26
        disc = Image.new("RGBA", (r * 2, r * 2), (0, 0, 0, 0))
        mask = Image.new("L", (r * 2, r * 2), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, r * 2 - 1, r * 2 - 1], fill=255)
        scaled = resize(avatar, (r * 2, r * 2))
        scaled.putalpha(mask)
        disc.alpha_composite(scaled)
        content.alpha_composite(disc, (cx - r, cy - r))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=quality, width=2)

    # ---- 右侧头部
    text_x = pad + art + 26
    name_font = font_set.get(38, True)
    name = fit_text(draw, recipe.display_name, name_font, width - text_x - pad - 90)
    bold_text(draw, (text_x, pad), name, name_font, font_set)
    draw.text(
        (width - pad, pad + 12),
        f"#{recipe.number_text}",
        font=font_set.get(17),
        fill=DIM,
        anchor="rt",
    )

    cursor = pad + 54
    chips: List[Tuple[str, Tuple[int, int, int], Tuple[int, int, int]]] = []
    if recipe.type:
        chips.append((recipe.type, quality, TYPE_CHIP_INK))
    if recipe.is_miracle and recipe.miracle_label and recipe.miracle_label != recipe.type:
        chips.append((recipe.miracle_label, (246, 204, 82), TYPE_CHIP_INK))
    if chips:
        chip_row(draw, text_x, cursor, chips, font_set.get(15, True), width - text_x - pad, height=28, line_gap=34)
    cursor += 40

    meta_parts: List[str] = []
    if recipe.quality:
        meta_parts.append(f"{grade_text(recipe.quality)}品质")
    if recipe.level_text:
        meta_parts.append(recipe.level_text)
    if recipe.strength is not None:
        meta_parts.append(f"力气 +{recipe.strength}")
    if recipe.cuisine:
        meta_parts.append(recipe.cuisine)
    draw.text(
        (text_x, cursor),
        fit_text(draw, " · ".join(meta_parts), font_set.get(17), width - text_x - pad),
        font=font_set.get(17),
        fill=DIM,
    )

    # ---- 分隔线
    cursor = pad + art + 22
    draw.line([(pad, cursor), (width - pad, cursor)], fill=LINE, width=1)
    cursor += 24

    # ---- 食材
    if recipe.is_miracle:
        draw.text(
            (pad, cursor),
            "奇迹盛宴：不消耗食材，也不需要用厨具。",
            font=font_set.get(17),
            fill=DIM,
        )
        cursor += 36
    elif recipe.ingredients:
        cursor = _section_title(draw, pad, cursor, "食材", font_set)
        slot_colors = {key: hex_to_rgb(value, TILE_BG) for key, value in book.quality_colors.items()}
        for ingredient in recipe.ingredients:
            _draw_ingredient_row(
                content, draw, ingredient, pad, cursor, images, font_set, slot_colors
            )
            cursor += 52
        cursor += 8

    # ---- 厨具
    if recipe.kitchen is not None:
        kitchen = recipe.kitchen
        radius = 22
        cy = cursor + 26
        icon = open_image(images.get(kitchen.icon) if kitchen.icon else None, "厨具图标")
        icon_disc(
            content,
            draw,
            icon,
            pad + radius,
            cy,
            radius,
            ring=(110, 125, 160),
            fill=TILE_BG,
            placeholder="?",
            font=font_set.get(20, True),
            placeholder_fill=DIM,
        )
        draw.text((pad + radius * 2 + 16, cy), "厨具", font=font_set.get(16), fill=FAINT, anchor="lm")
        draw.text(
            (pad + radius * 2 + 16 + text_width(draw, "厨具", font_set.get(16)) + 10, cy),
            kitchen.name,
            font=font_set.get(19, True),
            fill=CREAM if kitchen.specified else DIM,
            anchor="lm",
        )
        cursor += 56

    # ---- 标签行
    tags: List[Tuple[str, Tuple[int, int, int], Tuple[int, int, int]]] = []
    if recipe.buff is not None:
        tags.append((recipe.buff.label, (86, 130, 90), (255, 255, 255)))
    if recipe.strength is not None:
        tags.append((f"力气 +{recipe.strength}", (52, 62, 96), CREAM))
    for tag in recipe.food_tags:
        tags.append((tag, (52, 62, 96), CREAM))
    if recipe.cuisine:
        tags.append((recipe.cuisine, (70, 58, 92), CREAM))
    if tags:
        used = chip_row(
            draw,
            pad,
            cursor,
            tags,
            font_set.get(15),
            width - pad * 2,
            height=32,
            line_gap=40,
        )
        cursor += used + 18

    # ---- 描述
    if recipe.description:
        cursor += draw_paragraph(
            draw,
            recipe.description,
            font_set.get(17),
            pad,
            cursor,
            width - pad * 2,
            line_height=27,
            fill=(206, 212, 226),
            max_lines=8,
        )
        cursor += 10

    # ---- 获取途径
    for source in recipe.sources:
        cursor += draw_paragraph(
            draw,
            f"获取途径：{source}",
            font_set.get(15),
            pad,
            cursor,
            width - pad * 2,
            line_height=23,
            fill=FAINT,
            max_lines=3,
        )
        cursor += 4

    if recipe.incomplete_notice:
        cursor += draw_paragraph(
            draw,
            recipe.incomplete_notice,
            font_set.get(15),
            pad,
            cursor,
            width - pad * 2,
            line_height=23,
            fill=(226, 182, 92),
            max_lines=2,
        )

    right = f"#{recipe.number_text}" + (f" · {recipe.type}" if recipe.type else "")
    return finish(content, width, fonts=font_set, pad=pad, right_text=right)


# ------------------------------------------------------------------ 目录卡片


def render_recipe_catalog(
    book: RecipeBook,
    recipes: Sequence[Recipe],
    images: Dict[str, Optional[bytes]],
    *,
    page: int = 1,
    total_pages: int = 1,
    total_items: Optional[int] = None,
    spec: str = "",
    fonts: Optional[FontSet] = None,
    width: int = 1200,
    columns: int = 5,
) -> bytes:
    """菜谱目录：一页若干道菜，带菜图、编号、名称和类型。

    不知道菜名的人可以一页页翻，也可以按类型 / 厨具 / 关键词过滤后再翻。
    """
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 40
    gap = 16
    cell_w = (width - pad * 2 - gap * (columns - 1)) // columns
    art = cell_w - 12
    cell_h = art + 92
    rows = max(1, math.ceil(max(1, len(recipes)) / columns))

    estimate = pad + 76 + rows * (cell_h + 16) + 90
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    title_font = font_set.get(36, True)
    title = "菜谱目录" + (f" · {spec}" if spec else "")
    bold_text(draw, (pad, pad), fit_text(draw, title, title_font, width - pad * 2 - 260), title_font, font_set)
    page_text = f"共 {total_items if total_items is not None else len(recipes)} 道 · 第 {page}/{total_pages} 页"
    draw.text((width - pad, pad + 14), page_text, font=font_set.get(17), fill=DIM, anchor="rt")

    top = pad + 66
    for index, recipe in enumerate(recipes):
        row, col = divmod(index, columns)
        x = pad + col * (cell_w + gap)
        y = top + row * (cell_h + 16)
        _draw_catalog_cell(content, draw, recipe, images, x, y, cell_w, art, font_set)

    footer_y = top + rows * (cell_h + 16) + 10
    draw.line([(pad, footer_y), (width - pad, footer_y)], fill=LINE, width=1)
    footer_hint = (
        f"下一页：/菜谱 列表 {spec + ' ' if spec else ''}{page + 1}"
        if page < total_pages
        else "已到最后一页"
    )
    draw.text((pad, footer_y + 14), "数据来源：布谷工具箱 · bugu.nsun200512.cc", font=font_set.get(15), fill=FAINT)
    draw.text((width - pad, footer_y + 14), footer_hint, font=font_set.get(15), fill=FAINT, anchor="rt")
    return flatten(content, width)


def _draw_catalog_cell(
    canvas,
    draw: Draw,
    recipe: Recipe,
    images: Dict[str, Optional[bytes]],
    x: int,
    y: int,
    cell_w: int,
    art: int,
    fonts: FontSet,
) -> None:
    quality = hex_to_rgb(recipe.panel_color, (156, 194, 194))
    draw.rounded_rectangle(
        [x, y, x + cell_w, y + art],
        14,
        fill=mix(quality, BG_BOTTOM, 0.80),
        outline=quality,
        width=2,
    )
    dish = open_image(images.get(recipe.dish) if recipe.dish else None, "菜品图")
    if dish is not None:
        box = art - 26
        scale = min(box / dish.width, box / dish.height)
        dish = resize(dish, (max(1, round(dish.width * scale)), max(1, round(dish.height * scale))))
        canvas.alpha_composite(dish, (x + (cell_w - dish.width) // 2, y + (art - dish.height) // 2))
    else:
        draw.text(
            (x + cell_w / 2, y + art / 2),
            "？？？" if recipe.incomplete else "菜",
            font=fonts.get(30, True),
            fill=DIM,
            anchor="mm",
        )

    # 编号 + 品质角标
    draw.rounded_rectangle([x + 8, y + 8, x + 62, y + 34], 13, fill=(18, 24, 50))
    draw.text((x + 35, y + 21), f"#{recipe.number_text}", font=fonts.get(14), fill=CREAM, anchor="mm")
    if recipe.quality:
        color = hex_to_rgb(recipe.panel_color, (156, 194, 194))
        draw.ellipse([x + cell_w - 34, y + 8, x + cell_w - 8, y + 34], fill=color)
        draw.text(
            (x + cell_w - 21, y + 21), recipe.quality, font=fonts.get(15, True), fill=(33, 32, 26), anchor="mm"
        )

    # 名称
    name_font = fonts.get(18, True)
    lines = wrap_text(draw, recipe.display_name, name_font, cell_w - 8, max_lines=2)
    for i, line in enumerate(lines):
        draw.text(
            (x + cell_w / 2, y + art + 12 + i * 24), line, font=name_font, fill=CREAM, anchor="mt"
        )

    # 类型 / 厨具
    meta = [recipe.type or "未分类"]
    if recipe.kitchen is not None and recipe.kitchen.specified:
        meta.append(recipe.kitchen.name)
    draw.text(
        (x + cell_w / 2, y + art + 14 + len(lines) * 24),
        fit_text(draw, " · ".join(meta), fonts.get(14), cell_w - 8),
        font=fonts.get(14),
        fill=DIM,
        anchor="mt",
    )
