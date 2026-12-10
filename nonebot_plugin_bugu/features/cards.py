"""布谷列表和详情共用的图文卡片。"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Mapping, Optional

from ..draw import (
    CREAM,
    DIM,
    LINE,
    SOURCE_TEXT,
    TILE_BG,
    YELLOW,
    bold_text,
    chip,
    finish,
    fit_text,
    icon_disc,
    number_badge,
    require_pillow,
    rounded,
    wrap_text,
)
from ..fonts import FontSet

WIDTH = 1000
PAD = 36
LINE_HEIGHT = 32
ROW_PAD = 16
ROW_GAP = 12
HEADER_HEIGHT = 128
MAX_HEIGHT = 1450
MAX_SECTION_LINES = 24
ICON_RADIUS = 43
ICON_INSET = 112
THUMBNAIL_SIZE = (132, 84)
THUMBNAIL_INSET = 156


@dataclass(frozen=True)
class CardSection:
    title: str
    lines: tuple[str, ...] = ()
    number: int = 0
    icon_url: str = ""
    thumbnail_url: str = ""


@dataclass(frozen=True)
class CardContent:
    title: str
    subtitle: str
    page_label: str
    sections: tuple[CardSection, ...]
    copy_text: str = ""
    preview_url: str = ""


def _asset_image(data: Optional[bytes], size: tuple[int, int], *, trim: bool = False):
    if not data:
        return None
    from PIL import Image

    try:
        with Image.open(BytesIO(data)) as image:
            if image.width * image.height > 16_000_000:
                return None
            art = image.convert("RGBA")
            if trim:
                bounds = art.getchannel("A").getbbox()
                if bounds is None:
                    return None
                art = art.crop(bounds)
            art.thumbnail(size, Image.Resampling.LANCZOS)
            return art
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _layout(
    content: CardContent, draw, fonts: FontSet, preview_height: int, icons: dict, thumbnails: dict
):
    """按折行后的高度分页，尽量让单条记录留在同一张图片。"""
    pages = [[]]
    used = HEADER_HEIGHT + preview_height
    for section in content.sections:
        inset = 47 if section.number else 0
        icon = icons.get(section.icon_url)
        photo = thumbnails.get(section.thumbnail_url) if icon is None else None
        art_inset = ICON_INSET if icon is not None else THUMBNAIL_INSET if photo is not None else 0
        available = WIDTH - PAD * 2 - ROW_PAD * 2 - inset - art_inset
        lines = []
        for line_index, value in enumerate((section.title, *section.lines)):
            strong = line_index == 0
            font = fonts.get(25, True) if strong else fonts.get(21)
            for line in wrap_text(draw, value, font, available, max_lines=max(1, len(value))):
                lines.append((line, strong))
        for offset in range(0, len(lines), MAX_SECTION_LINES):
            chunk = lines[offset : offset + MAX_SECTION_LINES]
            height = ROW_PAD * 2 + LINE_HEIGHT * len(chunk)
            first = offset == 0
            if first and art_inset:
                art_height = ICON_RADIUS * 2 if icon is not None else THUMBNAIL_SIZE[1]
                height = max(height, art_height + ROW_PAD * 2)
            if used + height > MAX_HEIGHT:
                pages.append([])
                used = HEADER_HEIGHT
            pages[-1].append(
                (
                    section.number if first else 0,
                    inset,
                    chunk,
                    height,
                    icon if first else None,
                    photo if first else None,
                )
            )
            used += height + ROW_GAP
    return pages


def render_cards(
    content: CardContent,
    *,
    fonts: FontSet,
    images: Optional[Mapping[str, Optional[bytes]]] = None,
    preview: Optional[bytes] = None,
    source: str = SOURCE_TEXT,
    badge: str = "",
    hint: str = "",
) -> tuple[bytes, ...]:
    require_pillow()
    from PIL import Image, ImageDraw

    artwork = _asset_image(preview, (WIDTH - PAD * 2 - ROW_PAD * 2, 320))
    art_height = artwork.height + 22 if artwork else 0
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    images = images or {}
    icons = {
        url: _asset_image(images.get(url), (168, 168), trim=True)
        for url in dict.fromkeys(
            section.icon_url for section in content.sections if section.icon_url
        )
    }
    thumbnails = {
        url: _asset_image(images.get(url), THUMBNAIL_SIZE)
        for url in dict.fromkeys(
            section.thumbnail_url for section in content.sections if section.thumbnail_url
        )
    }
    pages = _layout(content, probe, fonts, art_height, icons, thumbnails)
    result = []
    for index, blocks in enumerate(pages, 1):
        top = HEADER_HEIGHT + (art_height if index == 1 else 0)
        body_height = sum(height + ROW_GAP for _, _, _, height, _, _ in blocks)
        canvas = Image.new("RGBA", (WIDTH, top + body_height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        title_font = fonts.get(40, True)
        label = content.page_label or badge
        badge_font = fonts.get(17, True)
        badge_width = int(draw.textlength(label, font=badge_font)) + 28 if label else 0
        bold_text(
            draw,
            (PAD, 33),
            fit_text(draw, content.title, title_font, WIDTH - PAD * 2 - badge_width - 18),
            title_font,
            fonts,
        )
        if content.subtitle:
            subtitle_font = fonts.get(20)
            draw.text(
                (PAD, 84),
                fit_text(draw, content.subtitle, subtitle_font, WIDTH - PAD * 2),
                font=subtitle_font,
                fill=DIM,
            )
        if label:
            chip(draw, WIDTH - PAD - badge_width, 41, label, badge_font)
        draw.line([(PAD, HEADER_HEIGHT - 16), (WIDTH - PAD, HEADER_HEIGHT - 16)], fill=LINE)
        if artwork is not None and index == 1:
            canvas.alpha_composite(
                rounded(artwork, 15), ((WIDTH - artwork.width) // 2, HEADER_HEIGHT)
            )
        y = top
        for number, inset, lines, height, icon, photo in blocks:
            draw.rounded_rectangle(
                (PAD, y, WIDTH - PAD, y + height), 15, fill=TILE_BG, outline=LINE
            )
            if number:
                number_badge(
                    draw,
                    PAD + 33,
                    y + ROW_PAD + LINE_HEIGHT // 2,
                    number,
                    fonts.get(17, True),
                    special=False,
                )
            if icon is not None:
                icon_disc(
                    canvas,
                    draw,
                    icon,
                    WIDTH - PAD - ICON_INSET // 2,
                    y + height // 2,
                    ICON_RADIUS,
                    ring=LINE,
                )
            if photo is not None:
                box_w, box_h = THUMBNAIL_SIZE
                right = WIDTH - PAD - ROW_PAD
                mid_y = y + height // 2
                draw.rounded_rectangle(
                    (right - box_w, mid_y - box_h // 2, right, mid_y + box_h // 2),
                    10,
                    outline=LINE,
                )
                canvas.alpha_composite(
                    rounded(photo, 10),
                    (
                        right - (box_w + photo.width) // 2,
                        mid_y - photo.height // 2,
                    ),
                )
            x = PAD + ROW_PAD + inset
            for row, (line, strong) in enumerate(lines):
                top_line = y + ROW_PAD + row * LINE_HEIGHT
                if strong:
                    bold_text(draw, (x, top_line), line, fonts.get(25, True), fonts)
                else:
                    fill = YELLOW if row == 1 and number else CREAM
                    draw.text((x, top_line + 3), line, font=fonts.get(21), fill=fill)
            y += height + ROW_GAP
        page = f"第 {index}/{len(pages)} 张" if len(pages) > 1 else ""
        footer = " · ".join(filter(None, (hint, page)))
        result.append(
            finish(canvas, WIDTH, fonts=fonts, pad=PAD, left_text=source, right_text=footer)
        )
    return tuple(result)
