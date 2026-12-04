"""Pillow 图片卡片：区域地图 + 点位详情。

风格对齐布谷工具箱的深色星空主题：深蓝底、奶白字、品牌黄点缀，
等级沿用站点配色（S 金 / A 紫 / B 蓝 / C 灰）。

两个入口：

* :func:`render_map_card` —— 区域地图，点位打编号，下面配三列图例；
* :func:`render_point_card` —— 点位详情，头图 + 按大类分组的图标墙。

实现上先把内容画在一张透明图层上，最后按实际内容高度裁切、贴到渐变底上再写页脚，
这样多一行少一行都不会出现大片空白或压字。
所有图片字节都由调用方先下好（异步），这里只做纯计算，方便丢进线程池。
"""

from __future__ import annotations

import io
import math
from typing import Dict, List, Optional, Sequence, Tuple

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - 依赖已写在 pyproject 里
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

from .fonts import FontError, FontSet, resolve_fonts
from .models import SeaMap, SeaPoint, Species, StarSeaData

RESAMPLE = getattr(getattr(Image, "Resampling", None), "LANCZOS", None)


class RenderError(RuntimeError):
    """图片渲染失败（缺字体 / 图片坏掉 / 没装 Pillow）。"""


# ------------------------------------------------------------------ 配色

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

GRADE_COLORS = {
    "S": (198, 158, 58),
    "A": (156, 134, 162),
    "B": (133, 181, 187),
    "C": (198, 193, 173),
}
GRADE_UNKNOWN = (158, 154, 139)

FOOTER_TEXT = "数据来源：布谷工具箱 · bugu.nsun200512.cc"


def _require_pillow() -> None:
    if Image is None or ImageDraw is None:
        raise RenderError("未安装 Pillow，无法渲染图片（pip install pillow）")


def grade_color(grade: str) -> Tuple[int, int, int]:
    return GRADE_COLORS.get((grade or "").upper(), GRADE_UNKNOWN)


# ------------------------------------------------------------------ 基础绘制


def _resize(image: Image.Image, size: Tuple[int, int]) -> Image.Image:
    return image.resize(size, RESAMPLE or Image.BICUBIC)


def _open_image(raw: Optional[bytes], label: str) -> Optional[Image.Image]:
    if not raw:
        return None
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
        return img.convert("RGBA")
    except Exception as exc:  # Pillow 对坏图会抛各种异常
        raise RenderError(f"{label}图片无法解析：{exc}") from exc


def _background(width: int, height: int) -> Image.Image:
    """竖向渐变底：上深蓝下近黑，比纯色更有层次。"""
    height = max(1, height)
    strip = Image.new("RGBA", (1, height))
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM))
        strip.putpixel((0, y), (*color, 255))
    return _resize(strip, (width, height))


def _rounded(image: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, image.size[0] - 1, image.size[1] - 1], radius, fill=255
    )
    out = image.convert("RGBA")
    out.putalpha(mask)
    return out


def _text_width(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    return draw.textlength(text, font=font)


def fit_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: float) -> str:
    """单行放不下就截断加省略号。"""
    text = text or ""
    if max_width <= 0 or _text_width(draw, text, font) <= max_width:
        return text
    ellipsis = "…"
    while text and _text_width(draw, text + ellipsis, font) > max_width:
        text = text[:-1]
    return (text + ellipsis) if text else ellipsis


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font,
    max_width: float,
    max_lines: int = 2,
) -> List[str]:
    """按宽度折行，最多 ``max_lines`` 行，最后一行超出就省略号。"""
    text = text or ""
    if not text or max_width <= 0:
        return []
    lines: List[str] = []
    rest = text
    while rest and len(lines) < max_lines:
        if _text_width(draw, rest, font) <= max_width:
            lines.append(rest)
            rest = ""
            break
        cut = len(rest)
        while cut > 1 and _text_width(draw, rest[:cut], font) > max_width:
            cut -= 1
        # 尽量在标点后断行，别把词劈开
        break_at = max(rest.rfind(sep, 0, cut) for sep in ("：", "，", "、", "（")) + 1
        if 3 < break_at < cut:
            cut = break_at
        lines.append(rest[:cut])
        rest = rest[cut:]
    if rest and lines:
        lines[-1] = fit_text(draw, lines[-1] + rest, font, max_width)
    return lines


def _star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill) -> None:
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = r if i % 2 == 0 else r * 0.45
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=fill)


def _chip(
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
    """画一个胶囊标签，返回占用的宽度。"""
    width = int(_text_width(draw, text, font)) + pad_x * 2
    draw.rounded_rectangle([x, y, x + width, y + height], radius, fill=fill)
    bbox = draw.textbbox((0, 0), text, font=font)
    text_h = bbox[3] - bbox[1]
    draw.text((x + pad_x, y + (height - text_h) / 2 - bbox[1]), text, font=font, fill=ink)
    return width


def _number_badge(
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


def _bold_text(draw, xy, text: str, font, fonts: FontSet, fill=CREAM, anchor=None) -> None:
    draw.text(
        xy,
        text,
        font=font,
        fill=fill,
        anchor=anchor,
        stroke_width=fonts.stroke(True),
        stroke_fill=fill,
    )


def _encode(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _resolve_fonts(fonts: Optional[FontSet]) -> FontSet:
    if fonts is not None:
        return fonts
    try:
        return resolve_fonts()
    except FontError as exc:
        raise RenderError(str(exc)) from exc


def _finish(
    content: Image.Image,
    width: int,
    *,
    fonts: FontSet,
    pad: int,
    left_text: str = FOOTER_TEXT,
    right_text: str = "",
) -> bytes:
    """按内容实际高度裁切，贴到渐变底上，再补页脚。"""
    bbox = content.getbbox()
    content_h = bbox[3] if bbox else 1
    content_h = max(1, min(content_h, content.height))
    height = content_h + 56

    canvas = _background(width, height)
    canvas.alpha_composite(content.crop((0, 0, width, content_h)))
    draw = ImageDraw.Draw(canvas)

    footer_y = height - 34
    draw.line([(pad, footer_y - 12), (width - pad, footer_y - 12)], fill=LINE, width=1)
    footer_font = fonts.get(15)
    draw.text((pad, footer_y), left_text, font=footer_font, fill=FAINT)
    if right_text:
        draw.text((width - pad, footer_y), right_text, font=footer_font, fill=FAINT, anchor="rt")
    return _encode(canvas)


# ------------------------------------------------------------------ 排序


def ordered_points(sea_map: SeaMap) -> List[SeaPoint]:
    """给点位编号的顺序（和文字版保持一致）。"""
    return sea_map.ordered_points()


def _map_kinds(data: StarSeaData, sea_map: SeaMap) -> List[str]:
    kinds: List[str] = []
    for point in sea_map.points:
        for species in data.species_of(point):
            if species.kind_name not in kinds:
                kinds.append(species.kind_name)
    return kinds


# ------------------------------------------------------------------ 区域地图


def render_map_card(
    data: StarSeaData,
    sea_map: SeaMap,
    image_bytes: Optional[bytes],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1200,
) -> bytes:
    """渲染一个区域的地图卡片：底图 + 编号点位 + 图例。"""
    _require_pillow()
    font_set = _resolve_fonts(fonts)

    base = _open_image(image_bytes, "地图底图")
    if base is None:
        raise RenderError("地图底图下载失败，先发文字版吧")

    pad = 40
    map_x = pad
    map_top = 116
    max_w = width - pad * 2
    max_h = 760
    scale = min(max_w / base.width, max_h / base.height)
    map_w = max(1, round(base.width * scale))
    map_h = max(1, round(base.height * scale))

    points = ordered_points(sea_map)
    cols = 3
    rows = max(1, math.ceil(len(points) / cols))
    row_h = 56

    estimate_h = map_top + map_h + 26 + 34 + rows * row_h + 60 + 300
    content = Image.new("RGBA", (width, estimate_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    # ---- 标题区
    title_font = font_set.get(40, True)
    _bold_text(
        draw,
        (pad, 28),
        fit_text(draw, sea_map.display_name, title_font, max_w - 260),
        title_font,
        font_set,
    )
    subtitle_font = font_set.get(18)
    subtitle = f"{len(points)} 个点位 · {len(_map_kinds(data, sea_map))} 个大类 · {sea_map.code}"
    draw.text((pad, 80), subtitle, font=subtitle_font, fill=DIM)
    draw.text(
        (width - pad, 40),
        "星海地图 · 布谷工具箱",
        font=font_set.get(16),
        fill=FAINT,
        anchor="rt",
    )

    # ---- 底图
    map_img = _resize(base, (map_w, map_h))
    content.alpha_composite(_rounded(map_img, 18), (map_x, map_top))
    draw.rounded_rectangle(
        [map_x, map_top, map_x + map_w - 1, map_top + map_h - 1],
        18,
        outline=LINE,
        width=2,
    )

    # ---- 编号点位
    badge_font = font_set.get(17, True)
    for index, point in enumerate(points, start=1):
        px = map_x + point.x / 100 * map_w
        py = map_top + point.y / 100 * map_h
        offset = 18 if index < 10 else 22
        bx = min(max(px + offset, map_x + offset), map_x + map_w - offset)
        by = min(max(py - offset, map_top + offset), map_top + map_h - offset)
        draw.line([(px, py), (bx, by)], fill=(*YELLOW, 170), width=2)
        _number_badge(draw, bx, by, index, badge_font, special=point.special)

    # ---- 图例
    cursor = map_top + map_h + 26
    _bold_text(draw, (pad, cursor), "点位图例", font_set.get(19, True), font_set, fill=YELLOW)
    cursor += 34

    col_w = (width - pad * 2) // cols
    name_font = font_set.get(19, True)
    meta_font = font_set.get(15)
    small_badge_font = font_set.get(15, True)
    for i, point in enumerate(points):
        # 按列填充：1~5 在第一列，6~10 在第二列……
        col = i // rows
        row = i % rows
        x = pad + col * col_w
        y = cursor + row * row_h
        _number_badge(draw, x + 15, y + 16, i + 1, small_badge_font, special=point.special, radius=15)
        _bold_text(
            draw,
            (x + 40, y),
            fit_text(draw, point.name, name_font, col_w - 52),
            name_font,
            font_set,
        )
        draw.text(
            (x + 40, y + 27),
            fit_text(draw, _legend_meta(data, point), meta_font, col_w - 52),
            font=meta_font,
            fill=DIM,
        )
    cursor += rows * row_h

    # ---- 本区可初次偶遇
    encounters = [e.name for e in sea_map.encounters if e.name]
    if encounters:
        chip_w = _chip(
            draw,
            pad,
            cursor + 4,
            "本区可初次偶遇",
            font_set.get(14, True),
            fill=(44, 58, 96),
            ink=CREAM,
            pad_x=12,
            height=26,
            radius=13,
        )
        enc_font = font_set.get(16)
        draw.text(
            (pad + chip_w + 12, cursor + 7),
            fit_text(draw, " · ".join(encounters), enc_font, width - pad * 2 - chip_w - 24),
            font=enc_font,
            fill=DIM,
        )
        cursor += 34

    return _finish(
        content,
        width,
        fonts=font_set,
        pad=pad,
        right_text=f"{sea_map.code} · {len(points)} 个点位",
    )


def _legend_meta(data: StarSeaData, point: SeaPoint) -> str:
    species = data.species_of(point)
    if not species:
        return point.type_name or "特殊点位"
    kinds: List[str] = []
    for sp in species:
        if sp.kind_name not in kinds:
            kinds.append(sp.kind_name)
    return f"{'/'.join(kinds[:3])} · {len(species)} 种"


# ------------------------------------------------------------------ 点位详情


def render_point_card(
    data: StarSeaData,
    sea_map: SeaMap,
    point: SeaPoint,
    header_bytes: Optional[bytes],
    icon_bytes: Dict[int, Optional[bytes]],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1040,
) -> bytes:
    """渲染点位详情：头图 + 标题 + 按大类分组的图标墙。"""
    _require_pillow()
    font_set = _resolve_fonts(fonts)

    pad = 36
    banner_h = 200
    groups = _point_groups(data, point)
    columns = 6
    tile_w = (width - pad * 2) // columns
    tile_h = 138
    section_gap = 26
    target_w = width - pad * 2

    # 头图按原图比例定高：短图不硬拉、长图最多 300px，尽量把画面留全
    banner = _open_image(header_bytes, "点位头图")
    if banner is not None:
        src_w, src_h = banner.size
        if src_w > 0 and src_h > 0:
            banner_h = max(150, min(300, round(target_w * src_h / src_w)))

    total_tiles = sum(max(1, math.ceil(len(lst) / columns)) for _, lst, _ in groups)
    estimate_h = pad + banner_h + 120 + total_tiles * tile_h + len(groups) * 100 + 240
    content = Image.new("RGBA", (width, estimate_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    # ---- 头图
    if banner is not None:
        crop_ratio = target_w / banner_h
        src_w, src_h = banner.size
        if src_w / src_h > crop_ratio:
            new_w = max(1, int(src_h * crop_ratio))
            left = (src_w - new_w) // 2
            banner = banner.crop((left, 0, left + new_w, src_h))
        else:
            new_h = max(1, int(src_w / crop_ratio))
            top = (src_h - new_h) // 2
            banner = banner.crop((0, top, src_w, top + new_h))
        banner = _resize(banner, (target_w, banner_h))
        content.alpha_composite(_rounded(banner, 16), (pad, pad))
        draw.rounded_rectangle(
            [pad, pad, pad + target_w - 1, pad + banner_h - 1], 16, outline=LINE, width=2
        )
    else:
        draw.rounded_rectangle(
            [pad, pad, width - pad - 1, pad + banner_h - 1],
            16,
            fill=TILE_BG,
            outline=LINE,
            width=2,
        )
        draw.text(
            (width / 2, pad + banner_h / 2),
            point.type_name or "点位",
            font=font_set.get(30, True),
            fill=DIM,
            anchor="mm",
        )

    # ---- 标题
    cursor = pad + banner_h + 18
    title_font = font_set.get(38, True)
    title = sea_map.display_name if point.is_station else point.name
    title = fit_text(draw, title, title_font, width - pad * 2 - 170)
    _bold_text(draw, (pad, cursor), title, title_font, font_set)
    title_w = _text_width(draw, title, title_font)
    if point.type_name:
        _chip(draw, pad + title_w + 16, cursor + 8, point.type_name, font_set.get(17, True))

    cursor += 56
    species_total = sum(len(lst) for _, lst, _ in groups)
    if species_total:
        meta = f"{species_total} 种可采集物 · {len(groups)} 个大类 · {sea_map.display_name}"
    elif point.is_station and sea_map.encounters:
        meta = f"{point.type_name or '传送点'} · 本区可初次偶遇 {len(sea_map.encounters)} 位友邻"
    else:
        meta = f"{sea_map.display_name} · {point.type_name or '特殊点位'}"
    meta_font = font_set.get(18)
    draw.text((pad, cursor), fit_text(draw, meta, meta_font, width - pad * 2), font=meta_font, fill=DIM)

    cursor += 40

    # ---- 图标墙 / 特殊点位说明 / 旧四列兜底
    note = (point.note or "").strip()
    note_drawn = False
    if groups:
        for kind_name, species_list, section_note in groups:
            kind_font = font_set.get(24, True)
            _bold_text(draw, (pad, cursor), kind_name, kind_font, font_set, fill=YELLOW)
            kind_w = _text_width(draw, kind_name, kind_font)
            draw.text(
                (pad + kind_w + 10, cursor + 9),
                str(len(species_list)),
                font=font_set.get(15),
                fill=DIM,
            )
            cursor += 36
            if section_note:
                draw.text(
                    (pad, cursor),
                    fit_text(draw, section_note.replace("\n", " "), font_set.get(14), width - pad * 2),
                    font=font_set.get(14),
                    fill=FAINT,
                )
                cursor += 24
            cursor += 8

            flower_states = _flower_states(point, species_list)
            for index, species in enumerate(species_list):
                row, col = divmod(index, columns)
                cx = pad + col * tile_w + tile_w // 2
                cy = cursor + row * tile_h + 46
                _draw_species_tile(
                    content,
                    draw,
                    species,
                    cx,
                    cy,
                    radius=40,
                    icon_bytes=icon_bytes.get(species.id),
                    font_set=font_set,
                    name_width=tile_w - 12,
                    flower_state=flower_states.get(species.id),
                )
            cursor += math.ceil(len(species_list) / columns) * tile_h + section_gap
    elif point.special:
        # 传送点 / 星门这类特殊点位：列本区可偶遇的友邻 + 点位说明
        cursor = _draw_special_block(draw, sea_map, point, pad, cursor, target_w, font_set)
        note_drawn = True
    else:
        cursor = _draw_fallback_tags(draw, point, pad, cursor, width - pad * 2, font_set)
        cursor += 16

    # ---- 备注
    if note and not note_drawn:
        note_font = font_set.get(16)
        lines = wrap_text(draw, note, note_font, width - pad * 2, max_lines=3)
        for i, line in enumerate(lines):
            draw.text((pad, cursor + i * 24), line, font=note_font, fill=DIM)
        cursor += len(lines) * 24

    return _finish(
        content,
        width,
        fonts=font_set,
        pad=pad,
        right_text=f"{sea_map.display_name} · {species_total} 种" if species_total else "",
    )


def _point_groups(
    data: StarSeaData, point: SeaPoint
) -> List[Tuple[str, List[Species], str]]:
    """按大类分组；鲜花补「星屿状态」说明，创想卡补 kindNote。"""
    out: List[Tuple[str, List[Species], str]] = []
    for kind_name, species_list in data.groups_of(point):
        note = ""
        if species_list and species_list[0].kind_note:
            note = species_list[0].kind_note
        if species_list and species_list[0].kind == "鲜花":
            families: Dict[str, int] = {}
            for sp in species_list:
                families[sp.flower_family] = families.get(sp.flower_family, 0) + 1
            species_list = sorted(
                species_list,
                key=lambda sp: (
                    9
                    if point.hide_flower_state
                    else (sp.flower_state if families.get(sp.flower_family, 0) >= 3 else 9),
                    sp.sort,
                ),
            )
            if not note and species_list[0].flower_state_note:
                note = species_list[0].flower_state_note
        out.append((kind_name, species_list, note))
    return out


def _flower_states(point: SeaPoint, species_list: Sequence[Species]) -> Dict[int, int]:
    """鲜花角标：同一品种三色齐全才标状态（跟站点「未验证先按普通」的逻辑一致）。"""
    if point.hide_flower_state:
        return {}
    families: Dict[str, int] = {}
    for sp in species_list:
        families[sp.flower_family] = families.get(sp.flower_family, 0) + 1
    states: Dict[int, int] = {}
    for sp in species_list:
        if sp.flower_state is None:
            continue
        if families.get(sp.flower_family, 0) >= 3:
            states[sp.id] = sp.flower_state
    return states


def _draw_species_tile(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    species: Species,
    cx: float,
    cy: float,
    *,
    radius: int,
    icon_bytes: Optional[bytes],
    font_set: FontSet,
    name_width: float,
    flower_state: Optional[int] = None,
) -> None:
    color = grade_color(species.grade)
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=TILE_BG,
        outline=color,
        width=3,
    )

    icon = _open_image(icon_bytes, species.label or "物种")
    if icon is not None:
        # 按对角线内切，长条图标也不会越出圆
        scale = 2 * radius * 0.90 / math.hypot(max(1, icon.width), max(1, icon.height))
        icon = _resize(
            icon,
            (max(1, round(icon.width * scale)), max(1, round(icon.height * scale))),
        )
        canvas.alpha_composite(icon, (round(cx - icon.width / 2), round(cy - icon.height / 2)))
    else:
        draw.text(
            (cx, cy),
            (species.grade or "?"),
            font=font_set.get(28, True),
            fill=color,
            anchor="mm",
        )

    # 品质角标
    if species.grade:
        bx, by = cx + radius * 0.62, cy + radius * 0.58
        draw.ellipse([bx - 12, by - 12, bx + 12, by + 12], fill=color, outline=BG_BOTTOM, width=2)
        draw.text(
            (bx, by),
            species.grade,
            font=font_set.get(14, True),
            fill=TYPE_CHIP_INK,
            anchor="mm",
        )

    # 星屿特产小星标
    if species.islet_specialty:
        sx, sy = cx - radius * 0.66, cy - radius * 0.50
        draw.ellipse(
            [sx - 11, sy - 11, sx + 11, sy + 11],
            fill=SPECIALTY_BLUE,
            outline=BG_BOTTOM,
            width=2,
        )
        _star(draw, sx, sy, 6.5, (255, 255, 255))

    # 星屿状态角标（鲜花）
    if flower_state is not None:
        sx, sy = cx, cy - radius - 2
        draw.ellipse([sx - 12, sy - 12, sx + 12, sy + 12], fill=CREAM, outline=BG_BOTTOM, width=2)
        draw.text(
            (sx, sy),
            str(flower_state + 1),
            font=font_set.get(14, True),
            fill=TYPE_CHIP_INK,
            anchor="mm",
        )

    # 名字（最多两行）
    name_font = font_set.get(16)
    lines = wrap_text(draw, species.label, name_font, name_width, max_lines=2)
    for i, line in enumerate(lines):
        draw.text(
            (cx, cy + radius + 9 + i * 21),
            line,
            font=name_font,
            fill=CREAM,
            anchor="mt",
        )


def _draw_special_block(
    draw: ImageDraw.ImageDraw,
    sea_map: SeaMap,
    point: SeaPoint,
    x: int,
    y: int,
    max_width: int,
    font_set: FontSet,
) -> int:
    """传送点 / 星门：列本区可初次偶遇的友邻，再写一句点位说明。"""
    cursor = y
    if point.is_station and sea_map.encounters:
        _bold_text(draw, (x, cursor), "本区可初次偶遇", font_set.get(20, True), font_set, fill=YELLOW)
        cursor += 36
        chip_font = font_set.get(16)
        chip_x = x
        for encounter in sea_map.encounters:
            if not encounter.name:
                continue
            width = int(_text_width(draw, encounter.name, chip_font)) + 30
            if chip_x > x and chip_x + width > x + max_width:
                chip_x = x
                cursor += 40
            _chip(
                draw,
                chip_x,
                cursor,
                encounter.name,
                chip_font,
                fill=(40, 52, 88),
                ink=CREAM,
                pad_x=15,
                height=32,
                radius=16,
            )
            chip_x += width + 8
        cursor += 46

    note = (point.note or "").strip()
    if not note:
        note = "这片区域的传送点。" if point.is_station else "特殊点位，不产出采集物。"
    note_font = font_set.get(16)
    lines = wrap_text(draw, note, note_font, max_width, max_lines=3)
    for i, line in enumerate(lines):
        draw.text((x, cursor + i * 24), line, font=note_font, fill=DIM)
    return cursor + len(lines) * 24


def _draw_fallback_tags(
    draw: ImageDraw.ImageDraw,
    point: SeaPoint,
    x: int,
    y: int,
    max_width: int,
    font_set: FontSet,
) -> int:
    """点位还没填物种时，用旧的四列（生物 / 树 / 花 / 特产）兜底。"""
    rows: List[Tuple[str, List[str]]] = [
        ("可能出现的生物类型", point.creatures),
        ("树类", point.trees),
        ("花卉类型", point.flowers),
        ("特产", [point.specialty] if point.specialty else []),
    ]
    cursor = y
    chip_font = font_set.get(15)
    for title, values in rows:
        if not values:
            continue
        draw.text((x, cursor), title, font=font_set.get(18, True), fill=YELLOW)
        cursor += 30
        chip_x = x
        for value in values:
            width = int(_text_width(draw, value, chip_font)) + 24
            if chip_x + width > x + max_width:
                chip_x = x
                cursor += 36
            _chip(
                draw,
                chip_x,
                cursor,
                value,
                chip_font,
                fill=(40, 52, 88),
                ink=CREAM,
                pad_x=12,
                height=30,
                radius=15,
            )
            chip_x += width + 8
        cursor += 44
    if cursor == y:
        draw.text((x, y), "这个点位还没有填写采集物。", font=font_set.get(16), fill=DIM)
        cursor += 30
    return cursor
