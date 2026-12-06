"""星海地图卡片：区域底图 + 点位详情。

两张图都遵循布谷工具箱的深色星空主题，等级沿用站点配色
（S 金 / A 紫 / B 蓝 / C 灰）。
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from ...draw import (
    BG_BOTTOM,
    CREAM,
    DIM,
    FAINT,
    GRADE_UNKNOWN,
    LINE,
    SPECIALTY_BLUE,
    TILE_BG,
    TYPE_CHIP_INK,
    YELLOW,
    Draw,
    DrawError,
    bold_text,
    chip,
    draw_paragraph,
    finish,
    fit_text,
    flatten,
    grade_color,
    icon_disc,
    number_badge,
    open_image,
    require_pillow,
    resize,
    resolve_fontset,
    rounded,
    star,
    text_width,
    wrap_text,
)
from ...fonts import FontSet
from .data import SeaMap, SeaPoint, Species, StarSeaData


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


def _legend_meta(data: StarSeaData, point: SeaPoint) -> str:
    species = data.species_of(point)
    if not species:
        return point.type_name or "特殊点位"
    kinds: List[str] = []
    for sp in species:
        if sp.kind_name not in kinds:
            kinds.append(sp.kind_name)
    return f"{'/'.join(kinds[:3])} · {len(species)} 种"


def render_map_card(
    data: StarSeaData,
    sea_map: SeaMap,
    image_bytes: Optional[bytes],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1200,
) -> bytes:
    """渲染区域地图：底图 + 编号点位 + 图例。"""
    require_pillow()
    font_set = resolve_fontset(fonts)

    base = open_image(image_bytes, "地图底图")
    if base is None:
        raise DrawError("地图底图下载失败")

    pad = 40
    map_x = pad
    map_top = 116
    max_w = width - pad * 2
    scale = min(max_w / base.width, 760 / base.height)
    map_w = max(1, round(base.width * scale))
    map_h = max(1, round(base.height * scale))

    points = ordered_points(sea_map)
    cols = 3
    rows = max(1, math.ceil(len(points) / cols))
    row_h = 56

    from PIL import Image, ImageDraw

    estimate = map_top + map_h + 26 + 34 + rows * row_h + 60 + 300
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    # ---- 标题区
    title_font = font_set.get(40, True)
    bold_text(
        draw,
        (pad, 28),
        fit_text(draw, sea_map.display_name, title_font, max_w - 260),
        title_font,
        font_set,
    )
    subtitle = f"{len(points)} 个点位 · {len(_map_kinds(data, sea_map))} 个大类 · {sea_map.code}"
    draw.text((pad, 80), subtitle, font=font_set.get(18), fill=DIM)
    draw.text(
        (width - pad, 40),
        "星海地图 · 布谷工具箱",
        font=font_set.get(16),
        fill=FAINT,
        anchor="rt",
    )

    # ---- 底图
    map_img = resize(base, (map_w, map_h))
    content.alpha_composite(rounded(map_img, 18), (map_x, map_top))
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
        number_badge(draw, bx, by, index, badge_font, special=point.special)

    # ---- 图例
    cursor = map_top + map_h + 26
    bold_text(draw, (pad, cursor), "点位图例", font_set.get(19, True), font_set, fill=YELLOW)
    cursor += 34

    col_w = (width - pad * 2) // cols
    name_font = font_set.get(19, True)
    meta_font = font_set.get(15)
    small_badge_font = font_set.get(15, True)
    for i, point in enumerate(points):
        col = i // rows
        row = i % rows
        x = pad + col * col_w
        y = cursor + row * row_h
        number_badge(draw, x + 15, y + 16, i + 1, small_badge_font, special=point.special, radius=15)
        bold_text(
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
        chip_w = chip(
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
        draw.text(
            (pad + chip_w + 12, cursor + 7),
            fit_text(
                draw,
                " · ".join(encounters),
                font_set.get(16),
                width - pad * 2 - chip_w - 24,
            ),
            font=font_set.get(16),
            fill=DIM,
        )
        cursor += 32
    if sea_map.note:
        draw_paragraph(
            draw, sea_map.note, font_set.get(16), pad, cursor + 8, width - pad * 2,
            line_height=24, fill=DIM, max_lines=3,
        )

    return finish(
        content,
        width,
        fonts=font_set,
        pad=pad,
        right_text=f"{sea_map.code} · {len(points)} 个点位",
    )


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
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 36
    banner_h = 200
    groups = _point_groups(data, point)
    columns = 6
    tile_w = (width - pad * 2) // columns
    tile_h = 138
    section_gap = 26
    target_w = width - pad * 2

    banner = open_image(header_bytes, "点位头图")
    if banner is not None and banner.width and banner.height:
        banner_h = max(150, min(300, round(target_w * banner.height / banner.width)))

    total_tiles = sum(max(1, math.ceil(len(lst) / columns)) for _, lst, _ in groups)
    estimate = pad + banner_h + 120 + total_tiles * tile_h + len(groups) * 100 + 260
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    # ---- 头图
    if banner is not None:
        crop_ratio = target_w / banner_h
        if banner.width / banner.height > crop_ratio:
            new_w = max(1, int(banner.height * crop_ratio))
            left = (banner.width - new_w) // 2
            banner = banner.crop((left, 0, left + new_w, banner.height))
        else:
            new_h = max(1, int(banner.width / crop_ratio))
            top = (banner.height - new_h) // 2
            banner = banner.crop((0, top, banner.width, top + new_h))
        content.alpha_composite(resize(rounded(banner, 16), (target_w, banner_h)), (pad, pad))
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
    title = fit_text(draw, title, title_font, target_w - 170)
    bold_text(draw, (pad, cursor), title, title_font, font_set)
    if point.type_name:
        chip(draw, pad + text_width(draw, title, title_font) + 16, cursor + 8, point.type_name, font_set.get(17, True))

    cursor += 56
    species_total = sum(len(lst) for _, lst, _ in groups)
    if species_total:
        meta = f"{species_total} 种可采集物 · {len(groups)} 个大类 · {sea_map.display_name}"
    elif point.is_station and sea_map.encounters:
        meta = f"{point.type_name or '传送点'} · 本区可初次偶遇 {len(sea_map.encounters)} 位友邻"
    else:
        meta = f"{sea_map.display_name} · {point.type_name or '特殊点位'}"
    draw.text((pad, cursor), fit_text(draw, meta, font_set.get(18), target_w), font=font_set.get(18), fill=DIM)
    cursor += 40

    # ---- 内容
    notes = ["采集产物：" + "、".join(point.products)] if point.products else []
    notes.extend([point.note, sea_map.note])
    note = "\n".join(text.strip() for text in notes if text.strip())
    note_drawn = False
    if groups:
        for kind_name, species_list, section_note in groups:
            kind_font = font_set.get(24, True)
            bold_text(draw, (pad, cursor), kind_name, kind_font, font_set, fill=YELLOW)
            draw.text(
                (pad + text_width(draw, kind_name, kind_font) + 10, cursor + 9),
                str(len(species_list)),
                font=font_set.get(15),
                fill=DIM,
            )
            cursor += 36
            if section_note:
                draw.text(
                    (pad, cursor),
                    fit_text(draw, section_note.replace("\n", " "), font_set.get(14), target_w),
                    font=font_set.get(14),
                    fill=FAINT,
                )
                cursor += 24
            cursor += 8

            flower_states = _flower_states(point, species_list)
            for index, species in enumerate(species_list):
                row, col = divmod(index, columns)
                _draw_species_tile(
                    content,
                    draw,
                    species,
                    pad + col * tile_w + tile_w // 2,
                    cursor + row * tile_h + 46,
                    radius=40,
                    icon_bytes=icon_bytes.get(species.id),
                    font_set=font_set,
                    name_width=tile_w - 12,
                    flower_state=flower_states.get(species.id),
                )
            cursor += math.ceil(len(species_list) / columns) * tile_h + section_gap
    elif point.special:
        cursor = _draw_special_block(draw, sea_map, point, pad, cursor, target_w, font_set)
        note_drawn = True
    else:
        cursor = _draw_fallback_tags(draw, point, pad, cursor, target_w, font_set)
        cursor += 16

    if note_drawn:
        note = sea_map.note
    if note:
        cursor += draw_paragraph(
            draw, note, font_set.get(16), pad, cursor, target_w, line_height=24, max_lines=3
        )

    return finish(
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
    """鲜花角标：同一品种三色齐全才标状态。"""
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
    canvas,
    draw: Draw,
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
    icon = open_image(icon_bytes, species.label or "物种")
    icon_disc(
        canvas,
        draw,
        icon,
        cx,
        cy,
        radius,
        ring=color,
        fill=TILE_BG,
        placeholder=species.grade or "?",
        font=font_set.get(28, True),
        placeholder_fill=color,
    )

    # 品质角标
    if species.grade:
        bx, by = cx + radius * 0.62, cy + radius * 0.58
        draw.ellipse([bx - 12, by - 12, bx + 12, by + 12], fill=color, outline=BG_BOTTOM, width=2)
        draw.text(
            (bx, by), species.grade, font=font_set.get(14, True), fill=TYPE_CHIP_INK, anchor="mm"
        )

    # 星屿特产星标
    if species.islet_specialty:
        sx, sy = cx - radius * 0.66, cy - radius * 0.50
        draw.ellipse(
            [sx - 11, sy - 11, sx + 11, sy + 11], fill=SPECIALTY_BLUE, outline=BG_BOTTOM, width=2
        )
        star(draw, sx, sy, 6.5, (255, 255, 255))

    # 鲜花星屿状态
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
    for i, line in enumerate(wrap_text(draw, species.label, name_font, name_width, max_lines=2)):
        draw.text(
            (cx, cy + radius + 9 + i * 21), line, font=name_font, fill=CREAM, anchor="mt"
        )


def _draw_special_block(
    draw: Draw,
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
        bold_text(draw, (x, cursor), "本区可初次偶遇", font_set.get(20, True), font_set, fill=YELLOW)
        cursor += 36
        chip_font = font_set.get(16)
        chip_x = x
        for encounter in sea_map.encounters:
            if not encounter.name:
                continue
            width = int(text_width(draw, encounter.name, chip_font)) + 30
            if chip_x > x and chip_x + width > x + max_width:
                chip_x = x
                cursor += 40
            chip(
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

    note = point.note.strip()
    if not note:
        note = "这片区域的传送点。" if point.is_station else "特殊点位，不产出采集物。"
    return cursor + draw_paragraph(
        draw, note, font_set.get(16), x, cursor, max_width, line_height=24, max_lines=3
    )


def _draw_fallback_tags(
    draw: Draw,
    point: SeaPoint,
    x: int,
    y: int,
    max_width: int,
    font_set: FontSet,
) -> int:
    """点位还没填物种时，用旧的四列兜底。"""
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
            width = int(text_width(draw, value, chip_font)) + 24
            if chip_x > x and chip_x + width > x + max_width:
                chip_x = x
                cursor += 36
            chip(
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


# ------------------------------------------------------------------ 图鉴 / 点位清单


def render_species_catalog(
    data: StarSeaData,
    species_list: Sequence[Species],
    icon_bytes: Dict[int, Optional[bytes]],
    *,
    page: int = 1,
    total_pages: int = 1,
    total_items: Optional[int] = None,
    spec: str = "",
    fonts: Optional[FontSet] = None,
    width: int = 1200,
    columns: int = 8,
) -> bytes:
    """星海图鉴：一页若干物种，按品质配色，标出大类、特产与采集点数量。"""
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 40
    gap = 10
    cell_w = (width - pad * 2 - gap * (columns - 1)) // columns
    icon_r = 40
    cell_h = 170
    rows = max(1, math.ceil(max(1, len(species_list)) / columns))

    estimate = pad + 76 + rows * (cell_h + 10) + 90
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    title_font = font_set.get(36, True)
    title = "星海图鉴" + (f" · {spec}" if spec else "")
    bold_text(draw, (pad, pad), fit_text(draw, title, title_font, width - pad * 2 - 280), title_font, font_set)
    draw.text(
        (width - pad, pad + 14),
        f"共 {total_items if total_items is not None else len(species_list)} 种 · 第 {page}/{total_pages} 页",
        font=font_set.get(17),
        fill=DIM,
        anchor="rt",
    )

    top = pad + 66
    for index, species in enumerate(species_list):
        row, col = divmod(index, columns)
        cx = pad + col * (cell_w + gap) + cell_w // 2
        cy = top + row * (cell_h + 10) + icon_r + 6
        _draw_catalog_tile(
            content, draw, data, species, icon_bytes.get(species.id), cx, cy, icon_r, cell_w, font_set
        )

    footer_y = top + rows * (cell_h + 10) + 8
    draw.line([(pad, footer_y), (width - pad, footer_y)], fill=LINE, width=1)
    footer_hint = (
        f"下一页：/星海 列表 {spec + ' ' if spec else ''}{page + 1}"
        if page < total_pages
        else "已到最后一页"
    )
    draw.text((pad, footer_y + 14), "数据来源：布谷工具箱 · bugu.nsun200512.cc", font=font_set.get(15), fill=FAINT)
    draw.text((width - pad, footer_y + 14), footer_hint, font=font_set.get(15), fill=FAINT, anchor="rt")
    return flatten(content, width)


def _draw_catalog_tile(
    canvas,
    draw: Draw,
    data: StarSeaData,
    species: Species,
    icon_bytes: Optional[bytes],
    cx: float,
    cy: float,
    radius: int,
    cell_w: int,
    fonts: FontSet,
) -> None:
    color = grade_color(species.grade)
    icon = open_image(icon_bytes, species.label or "物种")
    icon_disc(
        canvas,
        draw,
        icon,
        cx,
        cy,
        radius,
        ring=color,
        fill=TILE_BG,
        placeholder=species.grade or "?",
        font=fonts.get(24, True),
        placeholder_fill=color,
    )
    if species.grade:
        bx, by = cx + radius * 0.66, cy + radius * 0.62
        draw.ellipse([bx - 11, by - 11, bx + 11, by + 11], fill=color, outline=BG_BOTTOM, width=2)
        draw.text((bx, by), species.grade, font=fonts.get(13, True), fill=TYPE_CHIP_INK, anchor="mm")
    if species.islet_specialty:
        sx, sy = cx - radius * 0.68, cy - radius * 0.52
        draw.ellipse([sx - 10, sy - 10, sx + 10, sy + 10], fill=SPECIALTY_BLUE, outline=BG_BOTTOM, width=2)
        star(draw, sx, sy, 6, (255, 255, 255))

    name_font = fonts.get(14)
    lines = wrap_text(draw, species.label, name_font, cell_w - 6, max_lines=2)
    for i, line in enumerate(lines):
        draw.text(
            (cx, cy + radius + 8 + i * 18), line, font=name_font, fill=CREAM, anchor="mt"
        )
    places = len(data.points_with_species(species.id))
    meta = f"{species.kind_name} · {places} 处"
    draw.text(
        (cx, cy + radius + 10 + len(lines) * 18),
        fit_text(draw, meta, fonts.get(12), cell_w - 4),
        font=fonts.get(12),
        fill=DIM,
        anchor="mt",
    )


def render_points_card(
    data: StarSeaData,
    sea_map: SeaMap,
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1000,
) -> bytes:
    """一个区域的点位清单：编号、名字、类型、物种数和主要大类。"""
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 36
    points = sea_map.ordered_points()
    row_h = 62
    estimate = pad + 84 + max(1, len(points)) * row_h + 80
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    title_font = font_set.get(36, True)
    bold_text(draw, (pad, pad), fit_text(draw, sea_map.display_name, title_font, width - pad * 2 - 200), title_font, font_set)
    draw.text(
        (width - pad, pad + 12),
        f"{len(points)} 个点位 · {sea_map.code}",
        font=font_set.get(17),
        fill=DIM,
        anchor="rt",
    )

    cursor = pad + 74
    name_font = font_set.get(20, True)
    meta_font = font_set.get(14)
    for index, point in enumerate(points, start=1):
        if index % 2 == 1:
            draw.rounded_rectangle(
                [pad - 8, cursor - 6, width - pad + 8, cursor + row_h - 14],
                10,
                fill=(22, 30, 62),
            )
        number_badge(draw, pad + 14, cursor + 18, index, font_set.get(14, True), special=point.special, radius=14)
        bold_text(draw, (pad + 40, cursor + 2), fit_text(draw, point.name, name_font, width - pad * 2 - 320), name_font, font_set)

        species = data.species_of(point)
        if species:
            kinds: List[str] = []
            for sp in species:
                if sp.kind_name not in kinds:
                    kinds.append(sp.kind_name)
            meta = f"{'/'.join(kinds[:3])} · {len(species)} 种"
        else:
            meta = point.type_name or "特殊点位"
        draw.text((pad + 40, cursor + 28), fit_text(draw, meta, meta_font, width - pad * 2 - 240), font=meta_font, fill=DIM)

        if point.type_name:
            label_w = int(text_width(draw, point.type_name, meta_font)) + 22
            draw.rounded_rectangle(
                [width - pad - label_w, cursor + 4, width - pad, cursor + 30],
                13,
                fill=(44, 58, 96),
            )
            draw.text(
                (width - pad - label_w / 2, cursor + 17),
                point.type_name,
                font=meta_font,
                fill=CREAM,
                anchor="mm",
            )
        cursor += row_h

    footer_y = cursor + 6
    draw.line([(pad, footer_y), (width - pad, footer_y)], fill=LINE, width=1)
    draw.text((pad, footer_y + 14), "数据来源：布谷工具箱 · bugu.nsun200512.cc", font=font_set.get(15), fill=FAINT)
    draw.text(
        (width - pad, footer_y + 14),
        f"点位详情：/星海点位 {(next((pt for pt in points if pt.species_ids), points[0]).name if points else '')}",

        font=font_set.get(15),
        fill=FAINT,
        anchor="rt",
    )
    return flatten(content, width)


def render_kind_index(
    data: StarSeaData,
    counts: Dict[str, int],
    icon_bytes: Dict[int, Optional[bytes]],
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1000,
) -> bytes:
    """图鉴索引：列出所有大类、数量，以及每个大类的几个代表物种。"""
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 36
    row_h = 86
    kinds = list(counts.items())
    estimate = pad + 96 + max(1, len(kinds)) * row_h + 80
    content = Image.new("RGBA", (width, estimate), (0, 0, 0, 0))
    draw = ImageDraw.Draw(content)

    title_font = font_set.get(38, True)
    bold_text(draw, (pad, pad), "星海图鉴", title_font, font_set)
    draw.text(
        (pad, pad + 56),
        f"{len(kinds)} 个大类 · {sum(counts.values())} 种，发送「星海 列表 <大类>」翻具体物种",
        font=font_set.get(16),
        fill=DIM,
    )

    top = pad + 104
    name_font = font_set.get(22, True)
    count_font = font_set.get(15)
    for index, (kind_name, count) in enumerate(kinds):
        y = top + index * row_h
        if index % 2 == 0:
            draw.rounded_rectangle([pad - 8, y - 6, width - pad + 8, y + row_h - 14], 12, fill=(22, 30, 62))
        bold_text(draw, (pad + 8, y + 8), kind_name, name_font, font_set)
        draw.text(
            (pad + 8 + text_width(draw, kind_name, name_font) + 12, y + 16),
            f"{count} 种",
            font=count_font,
            fill=FAINT,
        )

        samples = [sp for sp in data.species.values() if (sp.kind_name or sp.kind) == kind_name]
        samples.sort(key=lambda sp: (grade_color(sp.grade) == GRADE_UNKNOWN, sp.sort))
        samples = samples[:4]
        for i, species in enumerate(samples):
            cx = width - pad - 34 - (len(samples) - 1 - i) * 56
            icon = open_image(icon_bytes.get(species.id), species.label or "物种")
            icon_disc(
                content,
                draw,
                icon,
                cx,
                y + 36,
                24,
                ring=grade_color(species.grade),
                fill=TILE_BG,
                placeholder=species.grade or "?",
                font=font_set.get(14, True),
                placeholder_fill=grade_color(species.grade),
            )

    footer_y = top + len(kinds) * row_h + 4
    draw.line([(pad, footer_y), (width - pad, footer_y)], fill=LINE, width=1)
    draw.text((pad, footer_y + 14), "数据来源：布谷工具箱 · bugu.nsun200512.cc", font=font_set.get(15), fill=FAINT)
    return flatten(content, width)
