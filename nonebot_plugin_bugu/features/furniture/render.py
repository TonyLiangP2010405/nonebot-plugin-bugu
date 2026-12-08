"""家具详情与目录卡片。"""

from __future__ import annotations

import math
from typing import Dict, Optional, Sequence, Tuple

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
    open_image,
    require_pillow,
    resize,
    resolve_fontset,
    wrap_text,
)
from ...fonts import FontSet
from .data import Furniture, FurnitureBook

QUALITY_COLORS = {
    "金色": (198, 158, 58),
    "紫色": (156, 134, 162),
    "蓝色": (133, 181, 187),
    "白色": (198, 193, 173),
    "幻彩": (191, 149, 211),
}


def _quality_color(item: Furniture) -> Tuple[int, int, int]:
    return QUALITY_COLORS.get(item.quality, (158, 154, 139))


def _mix(color: Tuple[int, int, int], other: Tuple[int, int, int], ratio: float):
    return tuple(int(a + (b - a) * ratio) for a, b in zip(color, other))


def _value(text: str) -> str:
    return text or "待核实"


def _draw_field(draw: Draw, label: str, value: str, x: int, y: int, width: int, fonts: FontSet) -> int:
    bold_text(draw, (x, y), label, fonts.get(18, True), fonts, fill=YELLOW)
    used = draw_paragraph(
        draw,
        _value(value),
        fonts.get(17),
        x,
        y + 32,
        width,
        line_height=27,
        fill=(206, 212, 226),
        max_lines=8,
    )
    return 32 + used + 16


def render_furniture_card(
    book: FurnitureBook,
    item: Furniture,
    images: Dict[str, Optional[bytes]],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1000,
) -> bytes:
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 36
    art = 280
    quality = _quality_color(item)
    content = Image.new("RGBA", (width, 1400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    draw.rounded_rectangle(
        [pad, pad, pad + art, pad + art],
        20,
        fill=_mix(quality, BG_BOTTOM, 0.80),
        outline=quality,
        width=3,
    )
    artwork = open_image(images.get(item.icon) if item.icon else None, "家具图")
    if artwork is not None:
        box = art - 36
        scale = min(box / artwork.width, box / artwork.height)
        artwork = resize(
            artwork,
            (max(1, round(artwork.width * scale)), max(1, round(artwork.height * scale))),
        )
        content.alpha_composite(
            artwork,
            (pad + (art - artwork.width) // 2, pad + (art - artwork.height) // 2),
        )
    else:
        draw.text((pad + art / 2, pad + art / 2), "家", font=font_set.get(52, True), fill=DIM, anchor="mm")

    text_x = pad + art + 28
    right_w = width - text_x - pad
    name_font = font_set.get(38, True)
    name = fit_text(draw, item.name, name_font, right_w - 76)
    bold_text(draw, (text_x, pad), name, name_font, font_set)
    draw.text((width - pad, pad + 12), f"#{item.number_text}", font=font_set.get(17), fill=DIM, anchor="rt")

    chips = [
        (_value(item.category), quality, TYPE_CHIP_INK),
        (_value(item.quality), (52, 62, 96), CREAM),
        (_value(item.sub_type), (52, 62, 96), CREAM),
        (f"套组 · {_value(item.series_name)}", (52, 62, 96), CREAM),
    ]
    chip_row(draw, text_x, pad + 62, chips, font_set.get(15, True), right_w, height=30, line_gap=38)

    cursor = pad + art + 24
    draw.line([(pad, cursor), (width - pad, cursor)], fill=LINE, width=1)
    cursor += 24
    cursor += _draw_field(draw, "描述", item.description, pad, cursor, width - pad * 2, font_set)
    cursor += _draw_field(
        draw,
        "颜色",
        "、".join(item.colors),
        pad,
        cursor,
        width - pad * 2,
        font_set,
    )
    cursor += _draw_field(
        draw,
        "材质",
        "、".join(item.materials),
        pad,
        cursor,
        width - pad * 2,
        font_set,
    )
    cursor += _draw_field(draw, "获取途径", item.acquire_method, pad, cursor, width - pad * 2, font_set)

    return finish(content, width, fonts=font_set, pad=pad, right_text=f"#{item.number_text} · {item.category}")


def render_furniture_catalog(
    book: FurnitureBook,
    furniture: Sequence[Furniture],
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
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 40
    gap = 16
    cell_w = (width - pad * 2 - gap * (columns - 1)) // columns
    art = cell_w - 12
    cell_h = art + 94
    rows = max(1, math.ceil(max(1, len(furniture)) / columns))
    content = Image.new("RGBA", (width, pad + 76 + rows * (cell_h + 16) + 100), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    title_font = font_set.get(36, True)
    title = "家具目录" + (f" · {spec}" if spec else "")
    bold_text(draw, (pad, pad), fit_text(draw, title, title_font, width - pad * 2 - 270), title_font, font_set)
    page_text = f"共 {total_items if total_items is not None else len(furniture)} 件 · 第 {page}/{total_pages} 页"
    draw.text((width - pad, pad + 14), page_text, font=font_set.get(17), fill=DIM, anchor="rt")

    top = pad + 66
    for index, item in enumerate(furniture):
        row, col = divmod(index, columns)
        x = pad + col * (cell_w + gap)
        y = top + row * (cell_h + 16)
        _draw_catalog_cell(content, draw, item, images, x, y, cell_w, art, font_set)

    footer_y = top + rows * (cell_h + 16) + 10
    draw.line([(pad, footer_y), (width - pad, footer_y)], fill=LINE, width=1)
    footer_hint = (
        f"下一页：/家具 列表 {spec + ' ' if spec else ''}{page + 1}"
        if page < total_pages
        else "已到最后一页"
    )
    draw.text((pad, footer_y + 14), "数据来源：公开游戏图鉴", font=font_set.get(15), fill=FAINT)
    draw.text((width - pad, footer_y + 14), footer_hint, font=font_set.get(15), fill=FAINT, anchor="rt")
    return flatten(content, width)


def _draw_catalog_cell(
    canvas,
    draw: Draw,
    item: Furniture,
    images: Dict[str, Optional[bytes]],
    x: int,
    y: int,
    cell_w: int,
    art: int,
    fonts: FontSet,
) -> None:
    quality = _quality_color(item)
    draw.rounded_rectangle(
        [x, y, x + cell_w, y + art],
        14,
        fill=_mix(quality, BG_BOTTOM, 0.80) if quality else TILE_BG,
        outline=quality,
        width=2,
    )
    artwork = open_image(images.get(item.icon) if item.icon else None, "家具图")
    if artwork is not None:
        box = art - 26
        scale = min(box / artwork.width, box / artwork.height)
        artwork = resize(
            artwork,
            (max(1, round(artwork.width * scale)), max(1, round(artwork.height * scale))),
        )
        canvas.alpha_composite(artwork, (x + (cell_w - artwork.width) // 2, y + (art - artwork.height) // 2))
    else:
        draw.text((x + cell_w / 2, y + art / 2), "家", font=fonts.get(30, True), fill=DIM, anchor="mm")

    draw.rounded_rectangle([x + 8, y + 8, x + 66, y + 34], 13, fill=(18, 24, 50))
    draw.text((x + 37, y + 21), f"#{item.number_text}", font=fonts.get(14), fill=CREAM, anchor="mm")
    draw.rounded_rectangle([x + cell_w - 58, y + 8, x + cell_w - 8, y + 34], 13, fill=quality)
    draw.text(
        (x + cell_w - 33, y + 21),
        fit_text(draw, _value(item.quality), fonts.get(12, True), 42),
        font=fonts.get(12, True),
        fill=(33, 32, 26),
        anchor="mm",
    )

    name_font = fonts.get(18, True)
    lines = wrap_text(draw, item.name, name_font, cell_w - 8, max_lines=2)
    for index, line in enumerate(lines):
        draw.text((x + cell_w / 2, y + art + 12 + index * 24), line, font=name_font, fill=CREAM, anchor="mt")

    meta = [_value(item.sub_type)]
    if item.series_name:
        meta.append(item.series_name)
    draw.text(
        (x + cell_w / 2, y + art + 14 + len(lines) * 24),
        fit_text(draw, " · ".join(meta), fonts.get(14), cell_w - 8),
        font=fonts.get(14),
        fill=DIM,
        anchor="mt",
    )
