"""图片卡片的共用绘制工具。

背景渐变、圆角裁剪、文字截断 / 折行、胶囊、编号徽章、页脚……四个模块的卡片
（星海 / 菜谱 / 友邻 / 鲜花）都靠这一层，保证视觉一致。

所有函数都是同步的，调用方负责丢进线程池。
"""

from __future__ import annotations

import io
import math
from typing import Any, List, Optional, Sequence, Tuple

try:  # 没装 Pillow 时插件仍要能导入，具体报错留给渲染阶段
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - 依赖已写在 pyproject 里
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

from .fonts import FontError, FontSet, resolve_fonts

RESAMPLE = getattr(getattr(Image, "Resampling", None), "LANCZOS", None)

# ImageDraw.ImageDraw 的别名：渲染函数签名用它，模块没装 Pillow 时也不会炸
Draw = Any

# 布谷工具箱的深色星空主题
BG_TOP = (24, 34, 76)
BG_BOTTOM = (11, 16, 36)
CREAM = (252, 248, 225)
DIM = (138, 155, 186)
FAINT = (92, 107, 138)
YELLOW = (246, 204, 82)
LINE = (43, 59, 99)
TILE_BG = (30, 41, 78)
BADGE_BLUE = (32, 52, 92)
BADGE_BLUE_LINE = (108, 148, 210)
TYPE_CHIP_INK = (42, 33, 24)
SPECIALTY_BLUE = (59, 130, 196)
GREEN = (76, 175, 98)

GRADE_COLORS = {
    "S": (198, 158, 58),
    "A": (156, 134, 162),
    "B": (133, 181, 187),
    "C": (198, 193, 173),
}
GRADE_UNKNOWN = (158, 154, 139)

SOURCE_TEXT = "数据来源：布谷工具箱 · bugu.nsun200512.cc"


class DrawError(RuntimeError):
    """图片渲染失败（缺字体 / 图片坏掉 / 没装 Pillow）。"""


def require_pillow() -> None:
    if Image is None or ImageDraw is None:
        raise DrawError("未安装 Pillow，无法渲染图片（pip install pillow）")


def grade_color(grade: str) -> Tuple[int, int, int]:
    return GRADE_COLORS.get((grade or "").upper(), GRADE_UNKNOWN)


def resolve_fontset(fonts: Optional[FontSet]) -> FontSet:
    if fonts is not None:
        return fonts
    try:
        return resolve_fonts()
    except FontError as exc:
        raise DrawError(str(exc)) from exc


# ------------------------------------------------------------------ 图像


def resize(image: Image.Image, size: Tuple[int, int]) -> Image.Image:
    return image.resize((max(1, size[0]), max(1, size[1])), RESAMPLE or Image.BICUBIC)


def open_image(raw: Optional[bytes], label: str = "图片") -> Optional[Image.Image]:
    if not raw:
        return None
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
        return image.convert("RGBA")
    except Exception as exc:  # Pillow 对坏图会抛各种异常
        raise DrawError(f"{label}无法解析：{exc}") from exc


def background(width: int, height: int) -> Image.Image:
    """竖向渐变底：上深蓝下近黑。"""
    width = max(1, width)
    height = max(1, height)
    strip = Image.new("RGBA", (1, height))
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM))
        strip.putpixel((0, y), (*color, 255))
    return resize(strip, (width, height))


def rounded(image: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, image.size[0] - 1, image.size[1] - 1], radius, fill=255
    )
    out = image.convert("RGBA")
    out.putalpha(mask)
    return out


def cover(image: Image.Image, size: Tuple[int, int]) -> Image.Image:
    """等比缩放铺满目标框，居中裁切（不拉伸）。"""
    target_w, target_h = max(1, size[0]), max(1, size[1])
    scale = max(target_w / image.width, target_h / image.height)
    new_size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    scaled = resize(image, new_size)
    left = (scaled.width - target_w) // 2
    top = (scaled.height - target_h) // 2
    return scaled.crop((left, top, left + target_w, top + target_h))


# ------------------------------------------------------------------ 文字


def text_width(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    return draw.textlength(text, font=font)


def fit_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: float) -> str:
    """单行放不下就截断加省略号。"""
    text = text or ""
    if max_width <= 0 or text_width(draw, text, font) <= max_width:
        return text
    ellipsis = "…"
    while text and text_width(draw, text + ellipsis, font) > max_width:
        text = text[:-1]
    return (text + ellipsis) if text else ellipsis


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font,
    max_width: float,
    max_lines: int = 2,
    *,
    paragraph_gap: bool = False,
) -> List[str]:
    """按宽度折行，最多 ``max_lines`` 行，最后一行超出就省略号。

    ``paragraph_gap`` 决定原文换行怎么处理：``True`` 时空一行（人物介绍这种分段文字），
    ``False`` 时紧贴下一行（菜谱描述这种逐行排版）。
    """
    text = (text or "").replace("\r", "")
    if not text.strip() or max_width <= 0:
        return []
    lines: List[str] = []
    paragraphs = text.split("\n")
    for index, paragraph in enumerate(paragraphs):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if index and lines and paragraph_gap:
            lines.append("")
        rest = paragraph
        while rest and len(lines) < max_lines:
            if text_width(draw, rest, font) <= max_width:
                lines.append(rest)
                rest = ""
                break
            cut = len(rest)
            while cut > 1 and text_width(draw, rest[:cut], font) > max_width:
                cut -= 1
            break_at = max(rest.rfind(sep, 0, cut) for sep in ("：", "，", "、", "（")) + 1
            if 3 < break_at < cut:
                cut = break_at
            lines.append(rest[:cut])
            rest = rest[cut:]
        if rest and lines:
            lines[-1] = fit_text(draw, lines[-1] + rest, font, max_width)
        if len(lines) >= max_lines:
            break
    return lines


def draw_paragraph(
    draw: ImageDraw.ImageDraw,
    text: str,
    font,
    x: int,
    y: int,
    max_width: int,
    *,
    line_height: int,
    fill=DIM,
    max_lines: int = 8,
    paragraph_gap: bool = False,
) -> int:
    """画一段自动折行的文字，返回占用高度。"""
    lines = wrap_text(
        draw, text, font, max_width, max_lines=max_lines, paragraph_gap=paragraph_gap
    )
    for i, line in enumerate(lines):
        if not line:
            continue
        draw.text((x, y + i * line_height), line, font=font, fill=fill)
    return len(lines) * line_height


def bold_text(draw, xy, text: str, font, fonts: FontSet, fill=CREAM, anchor=None) -> None:
    """统一的「粗体」：真粗体直接用，模拟粗体加一圈同色描边。"""
    draw.text(
        xy,
        text,
        font=font,
        fill=fill,
        anchor=anchor,
        stroke_width=fonts.stroke(True),
        stroke_fill=fill,
    )


# ------------------------------------------------------------------ 组件


def star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill) -> None:
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = r if i % 2 == 0 else r * 0.45
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=fill)


def chip(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    font,
    *,
    fill=YELLOW,
    ink=TYPE_CHIP_INK,
    pad_x: int = 14,
    height: int = 34,
    radius: int = 17,
) -> int:
    """画一个胶囊标签，返回占用宽度。"""
    width = int(text_width(draw, text, font)) + pad_x * 2
    draw.rounded_rectangle([x, y, x + width, y + height], radius, fill=fill)
    bbox = draw.textbbox((0, 0), text, font=font)
    text_h = bbox[3] - bbox[1]
    draw.text((x + pad_x, y + (height - text_h) / 2 - bbox[1]), text, font=font, fill=ink)
    return width


def chip_row(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    items: Sequence[Tuple[str, Tuple[int, int, int], Tuple[int, int, int]]],
    font,
    max_width: int,
    *,
    height: int = 30,
    gap: int = 8,
    line_gap: int = 36,
) -> int:
    """把若干 ``(文字, 底色, 字色)`` 胶囊按行流式排好，返回占用高度。"""
    cursor_x = x
    cursor_y = y
    for text, fill, ink in items:
        width = int(text_width(draw, text, font)) + 24
        if cursor_x > x and cursor_x + width > x + max_width:
            cursor_x = x
            cursor_y += line_gap
        chip(
            draw,
            cursor_x,
            cursor_y,
            text,
            font,
            fill=fill,
            ink=ink,
            pad_x=12,
            height=height,
            radius=height // 2,
        )
        cursor_x += width + gap
    return cursor_y - y + height


def number_badge(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    number: int,
    font,
    *,
    special: bool,
    radius: Optional[int] = None,
) -> None:
    r = radius or (15 if number < 10 else 17)
    if special:
        fill, outline, ink = YELLOW, YELLOW, TYPE_CHIP_INK
    else:
        fill, outline, ink = BADGE_BLUE, BADGE_BLUE_LINE, CREAM
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline, width=2)
    draw.text((cx, cy), str(number), font=font, fill=ink, anchor="mm")


def check_mark(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: int,
    *,
    fill=GREEN,
    outline=(11, 16, 36),
) -> None:
    """右上角的绿色对勾（收集进度）。"""
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=fill,
        outline=outline,
        width=2,
    )
    r = radius * 0.5
    draw.line(
        [(cx - r * 0.8, cy + r * 0.1), (cx - r * 0.2, cy + r * 0.7), (cx + r, cy - r * 0.68)],
        fill=(255, 255, 255),
        width=max(2, radius // 5),
    )


def icon_disc(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    icon: Optional[Image.Image],
    cx: float,
    cy: float,
    radius: int,
    *,
    ring: Tuple[int, int, int] = TILE_BG,
    fill=TILE_BG,
    placeholder: str = "?",
    font=None,
    placeholder_fill=DIM,
) -> None:
    """画一个圆形图标位：有图就按对角线内切放进圆里，没图画占位字。"""
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=fill,
        outline=ring,
        width=3,
    )
    if icon is not None:
        scale = 2 * radius * 0.90 / math.hypot(max(1, icon.width), max(1, icon.height))
        scaled = resize(
            icon,
            (max(1, round(icon.width * scale)), max(1, round(icon.height * scale))),
        )
        canvas.alpha_composite(
            scaled, (round(cx - scaled.width / 2), round(cy - scaled.height / 2))
        )
    elif font is not None:
        draw.text((cx, cy), placeholder, font=font, fill=placeholder_fill, anchor="mm")


def encode(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def finish(
    content: Image.Image,
    width: int,
    *,
    fonts: FontSet,
    pad: int,
    left_text: str = SOURCE_TEXT,
    right_text: str = "",
) -> bytes:
    """按内容实际高度裁切，贴到渐变底上，再补页脚。"""
    bbox = content.getbbox()
    content_h = bbox[3] if bbox else 1
    content_h = max(1, min(content_h, content.height))
    height = content_h + 56

    canvas = background(width, height)
    canvas.alpha_composite(content.crop((0, 0, width, content_h)))
    draw = ImageDraw.Draw(canvas)

    footer_y = height - 34
    draw.line([(pad, footer_y - 12), (width - pad, footer_y - 12)], fill=LINE, width=1)
    footer_font = fonts.get(15)
    draw.text((pad, footer_y), left_text, font=footer_font, fill=FAINT)
    if right_text:
        draw.text((width - pad, footer_y), right_text, font=footer_font, fill=FAINT, anchor="rt")
    return encode(canvas)
