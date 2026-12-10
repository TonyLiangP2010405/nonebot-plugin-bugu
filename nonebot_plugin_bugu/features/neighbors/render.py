"""友邻档案卡：左边立绘，右边资料与介绍，下方是喜爱 / 好感 / 反感 / 关于。"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from ...draw import (
    CREAM,
    DIM,
    FAINT,
    LINE,
    TILE_BG,
    YELLOW,
    Draw,
    bold_text,
    chip,
    cover,
    draw_paragraph,
    finish,
    fit_text,
    open_image,
    require_pillow,
    resize,
    resolve_fontset,
    rounded,
    text_width,
)
from ...fonts import FontSet
from .data import Neighbor, NeighborBook, NeighborEntry

SECTION_ORDER: List[Tuple[str, str]] = [
    ("likes", "喜爱"),
    ("goodwill", "好感"),
    ("dislikes", "反感"),
]


def _draw_entries(
    canvas,
    draw: Draw,
    entries: Sequence[NeighborEntry],
    images: Dict[str, Optional[bytes]],
    x: int,
    y: int,
    max_width: int,
    fonts: FontSet,
) -> int:
    """一排带图标的词条胶囊，按行流式排列，返回占用高度。"""
    font = fonts.get(16)
    radius = 15
    row_h = 38
    gap = 8
    cursor_x = x
    cursor_y = y
    for entry in entries:
        icon = open_image(images.get(entry.icon) or images.get(entry.name), "词条图标")
        text_w = text_width(draw, entry.name, font)
        width = int(text_w + 26) + (radius * 2 + 10 if icon is not None else 0)
        if cursor_x > x and cursor_x + width > x + max_width:
            cursor_x = x
            cursor_y += row_h + gap
        draw.rounded_rectangle(
            [cursor_x, cursor_y, cursor_x + width, cursor_y + row_h],
            row_h // 2,
            fill=(40, 52, 88),
        )
        text_x = cursor_x + 13
        if icon is not None:
            disc = resize(icon, (radius * 2, radius * 2))
            mask = rounded(disc, radius)
            canvas.alpha_composite(mask, (cursor_x + 6, cursor_y + 4))
            text_x = cursor_x + 6 + radius * 2 + 8
        draw.text((text_x, cursor_y + row_h // 2), entry.name, font=font, fill=CREAM, anchor="lm")
        cursor_x += width + gap
    return cursor_y - y + row_h


def _draw_about(
    draw: Draw,
    entries: Sequence[NeighborEntry],
    x: int,
    y: int,
    max_width: int,
    fonts: FontSet,
) -> int:
    """关于：词条名 + 友邻能力（解锁条件）。"""
    cursor = y
    for entry in entries:
        cursor += draw_paragraph(
            draw, f"· {entry.name}", fonts.get(17, True), x, cursor, max_width,
            line_height=26, fill=CREAM, max_lines=2,
        )
        if entry.ability:
            detail = entry.ability
            if entry.ability_text:
                detail += f"：{entry.ability_text}"
            cursor += draw_paragraph(
                draw, detail, fonts.get(15), x + 16, cursor, max_width - 16,
                line_height=23, fill=DIM, max_lines=4,
            )
        cursor += 6
    return cursor - y


def render_neighbor_card(
    book: NeighborBook,
    neighbor: Neighbor,
    images: Dict[str, Optional[bytes]],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1000,
) -> bytes:
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 36
    portrait_w = 340
    portrait_h = 356
    right_x = pad + portrait_w + 30
    right_w = width - right_x - pad

    profile = neighbor.profile
    about = profile.about
    estimate = 36 + portrait_h + 40 + 4 * 90 + len(about) * 120 + 200
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    # ---- 立绘
    portrait = open_image(images.get(neighbor.portrait) if neighbor.portrait else None, "友邻立绘")
    if portrait is not None:
        art = cover(portrait, (portrait_w, portrait_h))
        content.alpha_composite(resize(rounded(art, 18), (portrait_w, portrait_h)), (pad, pad))
        draw.rounded_rectangle(
            [pad, pad, pad + portrait_w - 1, pad + portrait_h - 1], 18, outline=LINE, width=2
        )
    else:
        draw.rounded_rectangle(
            [pad, pad, pad + portrait_w - 1, pad + portrait_h - 1],
            18,
            fill=TILE_BG,
            outline=LINE,
            width=2,
        )
        draw.text(
            (pad + portrait_w / 2, pad + portrait_h / 2),
            neighbor.name,
            font=font_set.get(30, True),
            fill=DIM,
            anchor="mm",
        )

    # ---- 右侧资料
    cursor = pad + 2
    name_font = font_set.get(42, True)
    bold_text(draw, (right_x, cursor), fit_text(draw, neighbor.name, name_font, right_w), name_font, font_set)
    cursor += 62

    meta_chips: List[Tuple[str, Tuple[int, int, int], Tuple[int, int, int]]] = []
    if profile.job:
        meta_chips.append((profile.job, YELLOW, (42, 33, 24)))
    if profile.origin:
        meta_chips.append((profile.origin, (44, 58, 96), CREAM))
    if profile.birthday:
        meta_chips.append((profile.birthday, (44, 58, 96), CREAM))
    chip_x = right_x
    for text, fill, ink in meta_chips:
        chip_x += chip(draw, chip_x, cursor, text, font_set.get(15, True), fill=fill, ink=ink, height=30, radius=15) + 8
    cursor += 44

    if profile.intro_title:
        cursor += draw_paragraph(
            draw, profile.intro_title, font_set.get(21, True), right_x, cursor, right_w,
            line_height=30, fill=YELLOW, max_lines=2,
        )
        cursor += 6

    if profile.intro_text:
        cursor += draw_paragraph(
            draw, profile.intro_text, font_set.get(16), right_x, cursor, right_w,
            line_height=26, fill=(206, 212, 226), max_lines=9, paragraph_gap=True,
        )
    if neighbor.source_note:
        cursor += draw_paragraph(
            draw, neighbor.source_note, font_set.get(16), right_x, cursor, right_w,
            line_height=24, fill=DIM, max_lines=3,
        )

    # ---- 分隔线
    top_height = max(portrait_h + pad, cursor - pad) + 26
    draw.line([(pad, top_height), (width - pad, top_height)], fill=LINE, width=1)
    cursor = top_height + 24

    # ---- 喜爱 / 好感 / 反感
    for key, label in SECTION_ORDER:
        entries = profile.section(key)
        if not entries:
            continue
        bold_text(draw, (pad, cursor), label, font_set.get(19, True), font_set, fill=YELLOW)
        draw.text(
            (pad + text_width(draw, label, font_set.get(19, True)) + 10, cursor + 6),
            str(len(entries)),
            font=font_set.get(14),
            fill=FAINT,
        )
        cursor += 32
        cursor += _draw_entries(content, draw, entries, images, pad, cursor, width - pad * 2, font_set)
        cursor += 20

    # ---- 关于
    if about:
        bold_text(draw, (pad, cursor), "关于", font_set.get(19, True), font_set, fill=YELLOW)
        draw.text(
            (pad + text_width(draw, "关于", font_set.get(19, True)) + 10, cursor + 6),
            str(len(about)),
            font=font_set.get(14),
            fill=FAINT,
        )
        cursor += 32
        cursor += _draw_about(draw, about, pad, cursor, width - pad * 2, font_set)

    return finish(
        content,
        width,
        fonts=font_set,
        pad=pad,
        right_text=f"{profile.origin} · {profile.job}" if profile.job else profile.origin,
    )
