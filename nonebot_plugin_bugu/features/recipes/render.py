"""菜谱卡片。

版式照站点详情页改：左边一张品质色菜图，右边菜名 / 编号 / 类型 / 等级，
下面是食材、厨具、标签行，最后是获取途径与描述。
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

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
    chip,
    chip_row,
    draw_paragraph,
    finish,
    fit_text,
    icon_disc,
    open_image,
    require_pillow,
    resize,
    resolve_fontset,
    text_width,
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
    unlocked: bool = False,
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

    if unlocked:
        chip(
            draw,
            pad + 12,
            pad + art - 42,
            "已解锁",
            font_set.get(14, True),
            fill=(76, 175, 98),
            ink=(255, 255, 255),
            pad_x=12,
            height=26,
            radius=13,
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
