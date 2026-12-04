"""星海地图的文字回复与命令逻辑。"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from ...collection import KIND_STARSEA
from ...values import grade_text
from ..common import Reply, ReplyEnv, command_start, render_card, usage
from .data import SeaMap, SeaPoint, Species, StarSeaData
from .render import render_map_card, render_point_card
from .search import PointHit, find_maps, find_points, resolve_query, search_points

SPECIES_TAG_KINDS = ("S", "A", "B", "C")


# ------------------------------------------------------------------ 文案


def helper_text() -> str:
    return usage(
        "星海 [词] —— 智能识别区域 / 点位 / 物种",
        "星海地图 [区域] —— 区域地图卡片",
        "星海点位 <点位名> —— 点位详情卡片",
        "星海查 <物种 / 大类 / 点位名> —— 跨区域搜索",
    )


def map_list_text(data: StarSeaData) -> str:
    if not data.maps:
        return "布谷工具箱还没有星海地图数据。"
    lines = [f"星海地图 · {len(data.maps)} 个区域", ""]
    for sea_map in data.maps:
        lines.append(f"· {sea_map.display_name}（{sea_map.code}）{len(sea_map.points)} 个点位")
    lines.append("")
    lines.append(usage("星海地图 <区域代号> 查看地图，例如 星海地图 " + data.maps[0].code))
    return "\n".join(lines)


def map_text(
    data: StarSeaData, sea_map: SeaMap, collected: Optional[set] = None
) -> str:
    lines = [f"【{sea_map.display_name}】{sea_map.code} · {len(sea_map.points)} 个点位", ""]
    for point in sea_map.ordered_points():
        species = data.species_of(point)
        type_name = f" · {point.type_name}" if point.type_name else ""
        count = f"（{len(species)} 种" if species else "（"
        if species and collected:
            done = sum(1 for sp in species if sp.id in collected)
            count += f"·已收 {done}/{len(species)}"
        count += "）" if species else ""
        lines.append(f"· {point.name}{type_name}{count}")
    if sea_map.encounters:
        lines.append("")
        lines.append("本区可初次偶遇：" + "、".join(e.name for e in sea_map.encounters))
    lines.append("")
    lines.append(usage("星海点位 <点位名> 查看详情"))
    return "\n".join(lines)


def map_choices_text(maps: Sequence[SeaMap], query: str) -> str:
    lines = [f"「{query}」匹配到 {len(maps)} 个区域："]
    for sea_map in maps:
        lines.append(f"· {sea_map.display_name}（{sea_map.code}）")
    lines.append(usage(f"星海地图 {maps[0].code} 查看"))
    return "\n".join(lines)


def species_tag(species: Species) -> str:
    pieces = []
    if species.grade:
        pieces.append(species.grade)
    if species.islet_specialty:
        pieces.append("特产")
    meta = "·".join(pieces)
    return f"{species.label}({meta})" if meta else species.label


def point_text(
    data: StarSeaData,
    sea_map: SeaMap,
    point: SeaPoint,
    collected: Optional[set] = None,
) -> str:
    groups = data.groups_of(point)
    species_total = sum(len(lst) for _, lst in groups)
    head = [f"【{point.name}】{point.type_name or '点位'}"]
    if groups:
        line = f"{sea_map.display_name} · {species_total} 种可采集物 · {len(groups)} 个大类"
        if collected:
            done = sum(1 for sp in data.species_of(point) if sp.id in collected)
            line += f" · 已收集 {done}/{species_total}"
        head.append(line)
    elif point.is_station and sea_map.encounters:
        head.append(f"{point.type_name or '传送点'} · 本区可初次偶遇 {len(sea_map.encounters)} 位友邻")
    elif point.special:
        head.append(f"{sea_map.display_name} · {point.type_name or '特殊点位'}")
    else:
        head.append(f"{sea_map.display_name} · 特殊点位")

    if point.special and not groups:
        if point.is_station and sea_map.encounters:
            head.append("本区可初次偶遇：" + "、".join(e.name for e in sea_map.encounters))
        if point.note:
            head.append(point.note)
        return "\n".join(head)

    body: List[str] = []
    for kind_name, species_list in groups:
        names = "、".join(species_tag(sp) for sp in species_list)
        body.append(f"· {kind_name} {len(species_list)}：{names}")

    if not body:
        fallback: List[str] = []
        if point.creatures:
            fallback.append("生物类型：" + "、".join(point.creatures))
        if point.trees:
            fallback.append("树类：" + "、".join(point.trees))
        if point.flowers:
            fallback.append("花卉：" + "、".join(point.flowers))
        if point.specialty:
            fallback.append(f"特产：{point.specialty}")
        body.extend(f"· {item}" for item in fallback) if fallback else body.append(
            "· 这个点位还没有填写采集物"
        )

    text = "\n".join(head + [""] + body)
    if point.note:
        text += f"\n\n{point.note}"
    return text


def point_choices_text(points: Sequence[Tuple[SeaMap, SeaPoint]], query: str) -> str:
    lines = [f"「{query}」匹配到 {len(points)} 个点位："]
    for sea_map, point in points:
        lines.append(f"· {point.name}（{sea_map.display_name}）")
    lines.append(usage("星海点位 <点位名> 查看详情"))
    return "\n".join(lines)


def species_text(data: StarSeaData, species: Species, limit: int = 10) -> str:
    tags = [species.kind_name or species.kind, f"{grade_text(species.grade)}品质"]
    if species.islet_specialty:
        tags.append("星屿特产")
    lines = [species.label, " · ".join(tags)]
    if species.detail:
        lines.append(f"详情：{species.detail.strip()}")

    places = data.points_with_species(species.id)
    if places:
        lines.append(f"出现在 {len(places)} 个点位：")
        for sea_map, point in places[:limit]:
            lines.append(f"· {point.name}（{sea_map.display_name}）")
        if len(places) > limit:
            lines.append(f"…… 还有 {len(places) - limit} 个点位")
    else:
        lines.append("暂时没有点位收录这个物种。")
    return "\n".join(lines)


def search_text(
    data: StarSeaData, hits: Sequence[PointHit], query: str, limit: int = 12
) -> str:
    if not hits:
        return f"没找到和「{query}」有关的点位。"
    shown = list(hits[:limit])
    lines = [f"星海地图 · 搜索「{query}」"]
    if len(hits) > len(shown):
        lines.append(f"命中 {len(hits)} 个点位，只显示前 {len(shown)} 个")
    else:
        lines.append(f"命中 {len(hits)} 个点位")
    lines.append("")
    for index, hit in enumerate(shown, start=1):
        lines.append(f"{index}. {hit.point.name}（{hit.map_name}）")
        if hit.matched:
            preview = "、".join(hit.matched[:4])
            more = f" 等 {len(hit.matched)} 种" if len(hit.matched) > 4 else ""
            lines.append(f"   命中 {preview}{more}")
        else:
            lines.append("   点位名命中")
    lines.append("")
    lines.append(usage("星海点位 <点位名> 查看详情"))
    return "\n".join(lines)


def not_found_text(query: str, suggestions: Sequence[str]) -> str:
    lines = [f"没找到和「{query}」有关的区域 / 点位 / 物种。"]
    if suggestions:
        lines.append("是不是在找：" + "、".join(suggestions))
    lines.append(usage("星海地图 看看有哪些区域"))
    return "\n".join(lines)


def empty_text() -> str:
    return "布谷工具箱的星海地图还没有数据，等站点更新后再试吧。"


# ------------------------------------------------------------------ 出图


async def _map_reply(data: StarSeaData, sea_map: SeaMap, env: ReplyEnv) -> Reply:
    collected = env.collected_ids(KIND_STARSEA)
    png = None
    if env.can_render:
        raw = await env.client.get_image(sea_map.image)
        png = await render_card(
            render_map_card,
            data,
            sea_map,
            raw,
            fonts=env.fonts,
            collected=collected or None,
            label="星海地图卡片",
        )
    return png if png is not None else map_text(data, sea_map, collected or None)


async def _point_reply(data: StarSeaData, sea_map: SeaMap, point: SeaPoint, env: ReplyEnv) -> Reply:
    collected = env.collected_ids(KIND_STARSEA)
    png = None
    if env.can_render:
        species = data.species_of(point)
        urls = [point.header] + [sp.icon for sp in species if sp.has_icon]
        images = await env.client.get_images(urls)
        icons = {sp.id: images.get(sp.icon) for sp in species}
        png = await render_card(
            render_point_card,
            data,
            sea_map,
            point,
            images.get(point.header),
            icons,
            fonts=env.fonts,
            collected=collected or None,
            label="星海点位卡片",
        )
    return png if png is not None else point_text(data, sea_map, point, collected or None)


# ------------------------------------------------------------------ 命令


async def _map_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not data.maps:
        return empty_text()
    if not arg:
        return map_list_text(data)

    maps = find_maps(data, arg)
    if not maps:
        return await _smart_with_data(data, arg, env)
    if len(maps) > 1:
        return map_choices_text(maps, arg)
    return await _map_reply(data, maps[0], env)


async def _point_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return usage(
            "星海点位 <点位名>",
            "例：星海点位 迷途小屋之屿",
            "不知道点位名？先发 星海地图 看看",
        )

    points = find_points(data, arg)
    if not points:
        suggestions = resolve_query(data, arg).suggestions
        return not_found_text(arg, suggestions)
    if len(points) > 1:
        exact = [item for item in points if item[1].name == arg.strip()]
        if len(exact) == 1:
            return await _point_reply(data, exact[0][0], exact[0][1], env)
        return point_choices_text(points, arg)
    return await _point_reply(data, points[0][0], points[0][1], env)


async def _search_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return usage(
            "星海查 <物种名 / 大类 / 点位名>",
            "例：星海查 三色锦鲤",
            "　　：星海查 河鱼",
        )

    resolution = resolve_query(data, arg, limit=env.config.bugu_search_limit)
    if resolution.kind == "species" and resolution.species:
        return species_text(data, resolution.species[0])
    if resolution.kind == "point" and len(resolution.points) == 1:
        sea_map, point = resolution.points[0]
        return await _point_reply(data, sea_map, point, env)

    hits = search_points(data, arg)
    if not hits:
        return not_found_text(arg, resolution.suggestions)
    return search_text(data, hits, arg, limit=env.config.bugu_search_limit)


async def _smart_with_data(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    resolution = resolve_query(data, arg, limit=env.config.bugu_search_limit)
    if resolution.kind == "map":
        if len(resolution.maps) == 1:
            return await _map_reply(data, resolution.maps[0], env)
        return map_choices_text(resolution.maps, arg)
    if resolution.kind == "point" and len(resolution.points) == 1:
        sea_map, point = resolution.points[0]
        return await _point_reply(data, sea_map, point, env)
    if resolution.kind == "species" and resolution.species:
        return species_text(data, resolution.species[0])
    if resolution.kind == "search" and resolution.hits:
        return search_text(data, resolution.hits, arg, limit=env.config.bugu_search_limit)
    return not_found_text(arg, resolution.suggestions)


async def reply_map(arg: str, env: ReplyEnv) -> Reply:
    data = await env.client.get_starsea()
    return await _map_command(data, arg, env)


async def reply_point(arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return await _point_command(None, arg, env)  # type: ignore[arg-type]
    data = await env.client.get_starsea()
    return await _point_command(data, arg, env)


async def reply_search(arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return await _search_command(None, arg, env)  # type: ignore[arg-type]
    data = await env.client.get_starsea()
    return await _search_command(data, arg, env)


async def reply_smart(arg: str, env: ReplyEnv) -> Reply:
    """``星海 <任意词>``：子命令 / 智能识别。"""
    arg = (arg or "").strip()
    if not arg:
        return helper_text()

    for keyword, handler in (
        ("星海地图", reply_map),
        ("星海点位", reply_point),
        ("星海查", reply_search),
        ("地图", reply_map),
        ("点位", reply_point),
        ("查", reply_search),
        ("搜索", reply_search),
    ):
        if arg.startswith(keyword):
            return await handler(arg[len(keyword) :].strip(), env)

    data = await env.client.get_starsea()
    return await _smart_with_data(data, arg, env)


def command_prefix() -> str:
    return command_start()
