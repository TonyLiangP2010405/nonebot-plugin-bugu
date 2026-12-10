"""星海地图的文字回复与命令逻辑。"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from ...values import grade_rank, grade_text
from ..cards import CardSection
from ..common import (
    Reply,
    ReplyEnv,
    command_start,
    illustrated_reply,
    page_footer,
    paginate,
    render_card,
    split_page,
    usage,
)
from .data import SeaMap, SeaPoint, Species, StarSeaData
from .render import (
    render_kind_index,
    render_map_card,
    render_point_card,
    render_points_card,
    render_species_catalog,
)
from .search import PointHit, find_maps, find_points, match_kinds, resolve_query, search_points

SPECIES_TAG_KINDS = ("S", "A", "B", "C")


# ------------------------------------------------------------------ 文案


def helper_text() -> str:
    return usage(
        "星海 [词] —— 智能识别区域 / 点位 / 物种",
        "星海 列表 [大类] [页码] —— 按大类翻物种图鉴，不知道名字也能挑",
        "星海地图 [区域] —— 区域地图卡片",
        "星海点位 [区域 / 点位名] —— 区域点位清单 / 点位详情卡片",
        "星海查 <物种 / 大类 / 点位名> —— 跨区域搜索",
    )


def map_list_text(data: StarSeaData) -> str:
    if not data.maps:
        return "布谷工具箱还没有星海地图数据。"
    lines = [f"星海地图 · {len(data.maps)} 个区域", ""]
    for sea_map in data.maps:
        lines.append(f"· {sea_map.display_name}（{sea_map.code}）{len(sea_map.points)} 个点位")
    lines.append("")
    lines.append(usage(
        "星海地图 " + data.maps[0].code + " 看地图卡片",
        "星海点位 " + data.maps[0].code + " 看这个区域有哪些点位",
    ))
    return "\n".join(lines)


def map_text(data: StarSeaData, sea_map: SeaMap) -> str:
    lines = [f"【{sea_map.display_name}】{sea_map.code} · {len(sea_map.points)} 个点位", ""]
    for point in sea_map.ordered_points():
        species = data.species_of(point)
        type_name = f" · {point.type_name}" if point.type_name else ""
        count = f"（{len(species)} 种）" if species else ""
        lines.append(f"· {point.name}{type_name}{count}")
    if sea_map.note:
        lines.extend(("", sea_map.note))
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


def point_text(data: StarSeaData, sea_map: SeaMap, point: SeaPoint) -> str:
    groups = data.groups_of(point)
    species_total = sum(len(lst) for _, lst in groups)
    head = [f"【{point.name}】{point.type_name or '点位'}"]
    if groups:
        head.append(f"{sea_map.display_name} · {species_total} 种可采集物 · {len(groups)} 个大类")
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
        if sea_map.note:
            head.append(sea_map.note)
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

    if point.products:
        body.append("· 采集产物：" + "、".join(point.products))
    text = "\n".join(head + [""] + body)
    if point.note:
        text += f"\n\n{point.note}"
    if sea_map.note:
        text += f"\n\n{sea_map.note}"
    return text


def point_choices_text(points: Sequence[Tuple[SeaMap, SeaPoint]], query: str) -> str:
    lines = [f"「{query}」匹配到 {len(points)} 个点位："]
    for sea_map, point in points:
        lines.append(f"· {point.name}（{sea_map.display_name}）")
    lines.append(usage("星海点位 <点位名> 查看详情"))
    return "\n".join(lines)


def _kind_counts(data: StarSeaData) -> List[Tuple[str, int]]:
    counts: Dict[str, int] = {}
    for species in data.species.values():
        name = species.kind_name or species.kind
        counts[name] = counts.get(name, 0) + 1
    return list(counts.items())


def catalog_pool(data: StarSeaData, spec: str = "") -> List[Species]:
    """按大类 / 别名 / 名称筛物种，统一排序（品质 → 大类 → 站内顺序）。"""
    spec = (spec or "").strip()
    if not spec:
        pool = list(data.species.values())
    else:
        kinds = match_kinds(data, spec)
        if kinds:
            pool = [sp for sp in data.species.values() if sp.kind in kinds]
        else:
            pool = [sp for sp in data.species.values() if spec.casefold() in sp.label.casefold()]
    pool.sort(key=lambda sp: (grade_rank(sp.grade), sp.kind, sp.sort))
    return pool


def species_catalog_text(
    data: StarSeaData, spec: str = "", page: int = 1, per_page: int = 20
) -> str:
    """物种图鉴的文字版（图片渲染失败时用）。"""
    spec = (spec or "").strip()
    if not spec:
        kinds = _kind_counts(data)
        lines = [f"星海图鉴 · {len(kinds)} 个大类 / {len(data.species)} 种", ""]
        for name, count in kinds:
            lines.append(f"· {name} {count} 种")
        lines.append("")
        lines.append(usage(f"星海 列表 {kinds[0][0]} 看具体物种"))
        return "\n".join(lines)

    pool = catalog_pool(data, spec)
    if not pool:
        lines = [f"没找到和「{spec}」有关的物种。"]
        lines.append("大类有：" + "、".join(name for name, _ in _kind_counts(data)))
        lines.append(usage(f"星海 列表 {_kind_counts(data)[0][0]} 看看"))
        return "\n".join(lines)

    title = f"星海图鉴 · {spec}"
    items, page, total = paginate(pool, page, per_page)
    lines = [f"{title} · 共 {len(pool)} 种（第 {page}/{total} 页）", ""]
    for species in items:
        places = len(data.points_with_species(species.id))
        flags = [species.grade or "?", species.kind_name or species.kind]
        if species.islet_specialty:
            flags.append("特产")
        flags.append(f"{places} 处")
        lines.append(f"· {species.label}（{' · '.join(flags)}）")
    lines.append("")
    lines.append(page_footer(page, total, "星海 列表", spec))
    return "\n".join(lines)


def points_text(data: StarSeaData, sea_map: SeaMap) -> str:
    """一个区域的点位清单（不需要记点位名）。"""
    lines = [f"【{sea_map.display_name}】{len(sea_map.points)} 个点位", ""]
    for point in sea_map.ordered_points():
        species = data.species_of(point)
        meta = point.type_name or ""
        if species:
            meta = f"{meta} · {len(species)} 种" if meta else f"{len(species)} 种"
        lines.append(f"· {point.name}" + (f"（{meta}）" if meta else ""))
    lines.append("")
    first = sea_map.ordered_points()[0].name if sea_map.points else ""
    lines.append(usage(f"星海点位 {first} 看详情"))
    return "\n".join(lines)


async def kind_index_reply(data: StarSeaData, env: ReplyEnv) -> Reply:
    """图鉴首页：大类索引（图片版，失败退回文字）。"""
    counts = dict(_kind_counts(data))
    png = None
    if env.can_render:
        samples: Dict[int, Species] = {}
        for kind_name in counts:
            picked = [sp for sp in data.species.values() if (sp.kind_name or sp.kind) == kind_name][:4]
            for sp in picked:
                samples[sp.id] = sp
        images = await env.client.get_images([sp.icon for sp in samples.values()])
        png = await render_card(
            render_kind_index,
            data,
            counts,
            {sp.id: images.get(sp.icon) for sp in samples.values()},
            fonts=env.fonts,
            label="图鉴索引卡片",
        )
    return png if png is not None else species_catalog_text(data, "")


async def catalog_reply(data: StarSeaData, spec: str, page: int, env: ReplyEnv) -> Reply:
    """图鉴分页卡片。"""
    pool = catalog_pool(data, spec)
    if not pool:
        return species_catalog_text(data, spec, page)
    items, page, total = paginate(pool, page, 32)
    png = None
    if env.can_render:
        images = await env.client.get_images([sp.icon for sp in items if sp.has_icon])
        png = await render_card(
            render_species_catalog,
            data,
            items,
            {sp.id: images.get(sp.icon) for sp in items},
            page=page,
            total_pages=total,
            total_items=len(pool),
            spec=spec,
            fonts=env.fonts,
            label="星海图鉴卡片",
        )
    return png if png is not None else species_catalog_text(data, spec, page)


async def points_reply(data: StarSeaData, sea_map: SeaMap, env: ReplyEnv) -> Reply:
    """区域点位清单（图片版，失败退回文字）。"""
    png = None
    if env.can_render:
        png = await render_card(
            render_points_card, data, sea_map, fonts=env.fonts, label="点位清单卡片"
        )
    return png if png is not None else points_text(data, sea_map)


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
        if species.kind in {"昆虫", "河鱼", "海鱼", "海岸生物"}:
            lines.append("生物随星屿状态和刷新变化，所列点位为可能出没地点。")
    else:
        lines.append("暂时没有点位收录这个物种。")
    return "\n".join(lines)


async def _species_reply(data: StarSeaData, species: Species, env: ReplyEnv) -> Reply:
    fallback = species_text(data, species)
    return await illustrated_reply(
        env, species.label, [CardSection("", tuple(fallback.splitlines()[1:]), icon_url=species.icon)],
        fallback, subtitle="星海图鉴",
        copy_text="\n".join(usage(f"星海点位 {point.name}") for _, point in data.points_with_species(species.id)[:10]),
    )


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
    lines.append("生物随星屿状态和刷新变化，命中点位代表可能出现。")
    lines.append(usage("星海点位 <点位名> 查看详情"))
    return "\n".join(lines)


async def _point_search_reply(data: StarSeaData, hits: Sequence[PointHit], query: str, env: ReplyEnv) -> Reply:
    limit = env.config.bugu_search_limit
    shown = hits[:limit]
    rows = []
    for index, hit in enumerate(shown, 1):
        summary = "命中 " + "、".join(hit.matched[:4]) if hit.matched else "点位名命中"
        sample = None
        if not hit.point.header:
            sample = next((
                species for species in data.species_of(hit.point)
                if species.label in hit.matched and species.has_icon and species.icon
            ), None)
        if sample is not None:
            summary += f" · 图示 {sample.label}"
        rows.append(CardSection(
            hit.point.name, (hit.map_name, summary), index,
            icon_url=sample.icon if sample else "", thumbnail_url=hit.point.header,
        ))
    return await illustrated_reply(
        env, f"星海搜索「{query}」", rows, search_text(data, hits, query, limit),
        subtitle=f"命中 {len(hits)} 个点位" + (f" · 显示前 {limit} 个" if len(hits) > limit else ""),
        copy_text="\n".join(usage(f"星海点位 {hit.point.name}") for hit in shown),
        hint="命中点位是生物可能出现的地点",
    )


def not_found_text(query: str, suggestions: Sequence[str]) -> str:
    lines = [f"没找到和「{query}」有关的区域 / 点位 / 物种。"]
    if suggestions:
        lines.append("是不是在找：" + "、".join(suggestions))
    lines.append(usage(
        "星海 列表 按大类翻图鉴",
        "星海点位 先看区域有哪些点位",
    ))
    return "\n".join(lines)


def empty_text() -> str:
    return "布谷工具箱的星海地图还没有数据，等站点更新后再试吧。"


# ------------------------------------------------------------------ 出图


async def _map_reply(data: StarSeaData, sea_map: SeaMap, env: ReplyEnv) -> Reply:
    png = None
    if env.can_render:
        raw = await env.client.get_image(sea_map.image)
        png = await render_card(
            render_map_card, data, sea_map, raw, fonts=env.fonts, label="星海地图卡片"
        )
    return png if png is not None else map_text(data, sea_map)


async def _point_reply(data: StarSeaData, sea_map: SeaMap, point: SeaPoint, env: ReplyEnv) -> Reply:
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
            label="星海点位卡片",
        )
    return png if png is not None else point_text(data, sea_map, point)


# ------------------------------------------------------------------ 命令


async def _map_index_reply(data: StarSeaData, env: ReplyEnv) -> Reply:
    rows = [
        CardSection(
            sea_map.display_name, (f"{sea_map.code} · {len(sea_map.points)} 个点位", sea_map.note),
            thumbnail_url=sea_map.thumb or sea_map.image,
        )
        for sea_map in data.maps
    ]
    return await illustrated_reply(
        env, "星海地图", rows, map_list_text(data),
        copy_text="\n".join(usage(f"星海地图 {sea_map.code}") for sea_map in data.maps),
    )


async def _map_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not data.maps:
        return empty_text()
    if not arg:
        return await _map_index_reply(data, env)

    maps = find_maps(data, arg)
    if not maps:
        return await _smart_with_data(data, arg, env)
    if len(maps) > 1:
        return map_choices_text(maps, arg)
    return await _map_reply(data, maps[0], env)


async def _point_command(data: StarSeaData, arg: str, env: ReplyEnv) -> Reply:
    if not arg:
        return await _map_index_reply(data, env)

    points = find_points(data, arg)
    exact = [item for item in points if item[1].name == arg.strip()]
    if len(exact) == 1:
        return await _point_reply(data, exact[0][0], exact[0][1], env)

    # 给的是区域代号 / 区域名 → 列这个区域的点位
    maps = find_maps(data, arg)
    if len(maps) == 1:
        return await points_reply(data, maps[0], env)
    if len(maps) > 1:
        lines = [f"「{arg}」匹配到 {len(maps)} 个区域，想看哪个的点位？"]
        for sea_map in maps:
            lines.append(f"· {sea_map.display_name}（{sea_map.code}）")
        lines.append(usage(f"星海点位 {maps[0].code}"))
        return "\n".join(lines)

    if not points:
        suggestions = resolve_query(data, arg).suggestions
        lines = [not_found_text(arg, suggestions)]
        lines.append(usage("星海点位 " + data.maps[0].code + " 先看区域有哪些点位"))
        return "\n".join(lines)
    if len(points) > 1:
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
        return await _species_reply(data, resolution.species[0], env)
    if resolution.kind == "point" and len(resolution.points) == 1:
        sea_map, point = resolution.points[0]
        return await _point_reply(data, sea_map, point, env)

    hits = search_points(data, arg)
    if not hits:
        return not_found_text(arg, resolution.suggestions)
    return await _point_search_reply(data, hits, arg, env)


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
        return await _species_reply(data, resolution.species[0], env)
    if resolution.kind == "search" and resolution.hits:
        return await _point_search_reply(data, resolution.hits, arg, env)
    return not_found_text(arg, resolution.suggestions)


async def reply_map(arg: str, env: ReplyEnv) -> Reply:
    data = await env.client.get_starsea()
    return await _map_command(data, arg, env)


async def reply_point(arg: str, env: ReplyEnv) -> Reply:
    data = await env.client.get_starsea()
    return await _point_command(data, arg, env)


async def reply_catalog(arg: str, env: ReplyEnv) -> Reply:
    """``星海 列表``：按大类翻物种图鉴。"""
    data = await env.client.get_starsea()
    tokens, page = split_page((arg or "").split())
    spec = " ".join(tokens)
    if not spec:
        return await kind_index_reply(data, env)
    return await catalog_reply(data, spec, page, env)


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
        ("图鉴", reply_catalog),
        ("列表", reply_catalog),
    ):
        if arg.startswith(keyword):
            return await handler(arg[len(keyword) :].strip(), env)

    data = await env.client.get_starsea()
    return await _smart_with_data(data, arg, env)


def command_prefix() -> str:
    return command_start()
