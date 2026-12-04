"""文字版回复。

图片卡片是主菜，但图文降级、搜索列表、帮助这些场景都用文字，
另外很多群友只想要一行结论，文字反而更快。
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

from .models import SeaMap, SeaPoint, Species, StarSeaData
from .search import PointHit

GRADE_WORD = {"S": "金色", "A": "紫色", "B": "蓝色", "C": "普通"}


def grade_word(grade: str) -> str:
    return GRADE_WORD.get((grade or "").upper(), "未知")


def _cmd(start: str, name: str) -> str:
    return f"{start}{name}"


# ------------------------------------------------------------------ 帮助


def help_text(start: str = "/") -> str:
    return (
        "星海地图 · 星布谷地工具箱\n"
        f"{_cmd(start, '星海地图')} [区域]  查看区域地图，不填列出所有区域\n"
        f"{_cmd(start, '星海点位')} <点位名>  查看这个点位能采到什么\n"
        f"{_cmd(start, '星海查')} <关键词>  按物种 / 大类 / 点位名跨区域搜索\n"
        f"{_cmd(start, '星海')} <任意词>  智能识别区域 / 点位 / 物种\n"
        "\n"
        f"例：{_cmd(start, '星海地图')} H83\n"
        f"　　{_cmd(start, '星海点位')} 迷途小屋之屿\n"
        f"　　{_cmd(start, '星海查')} 三色锦鲤\n"
        "\n"
        "数据来源：布谷工具箱 bugu.nsun200512.cc"
    )


# ------------------------------------------------------------------ 区域


def map_list_text(data: StarSeaData) -> str:
    if not data.maps:
        return "布谷工具箱还没有星海地图数据。"
    lines = [f"星海地图 · {len(data.maps)} 个区域", ""]
    for sea_map in data.maps:
        lines.append(f"· {sea_map.display_name}（{sea_map.code}）{len(sea_map.points)} 个点位")
    lines.append("")
    lines.append(f"发送 {_cmd('/', '星海地图')} <区域代号> 查看区域地图，例如 星海地图 H83")
    return "\n".join(lines)


def map_text(data: StarSeaData, sea_map: SeaMap) -> str:
    """区域文字版：点位清单（图片渲染失败时的兜底）。"""
    lines = [f"【{sea_map.display_name}】{sea_map.code} · {len(sea_map.points)} 个点位", ""]
    for point in sea_map.ordered_points():
        count = len(data.species_of(point))
        type_name = f" · {point.type_name}" if point.type_name else ""
        lines.append(f"· {point.name}{type_name}" + (f"（{count} 种）" if count else ""))
    if sea_map.encounters:
        names = "、".join(e.name for e in sea_map.encounters)
        lines.append("")
        lines.append(f"本区可初次偶遇：{names}")
    lines.append("")
    lines.append(f"发送 {_cmd('/', '星海点位')} <点位名> 查看点位详情")
    return "\n".join(lines)


def map_choices_text(maps: Sequence[SeaMap], query: str) -> str:
    lines = [f"「{query}」匹配到 {len(maps)} 个区域："]
    for sea_map in maps:
        lines.append(f"· {sea_map.display_name}（{sea_map.code}）")
    lines.append(f"发送 {_cmd('/', '星海地图')} <区域代号> 查看，例如 星海地图 {maps[0].code}")
    return "\n".join(lines)


# ------------------------------------------------------------------ 点位


def species_tag(species: Species) -> str:
    """文字版里的物种短标签，如 ``疆星步甲(S★)``。"""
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
        return "\n".join(head)

    body: List[str] = []
    for kind_name, species_list in groups:
        names = "、".join(species_tag(sp) for sp in species_list)
        body.append(f"· {kind_name} {len(species_list)}：{names}")

    if not body:
        # 旧的四列兜底
        fallback: List[str] = []
        if point.creatures:
            fallback.append("生物类型：" + "、".join(point.creatures))
        if point.trees:
            fallback.append("树类：" + "、".join(point.trees))
        if point.flowers:
            fallback.append("花卉：" + "、".join(point.flowers))
        if point.specialty:
            fallback.append(f"特产：{point.specialty}")
        if fallback:
            body.extend(f"· {item}" for item in fallback)
        else:
            body.append("· 这个点位还没有填写采集物")

    text = "\n".join(head + [""] + body)
    if point.note:
        text += f"\n\n{point.note}"
    return text


def point_choices_text(points: Sequence[Tuple[SeaMap, SeaPoint]], query: str) -> str:
    lines = [f"「{query}」匹配到 {len(points)} 个点位："]
    for sea_map, point in points:
        lines.append(f"· {point.name}（{sea_map.display_name}）")
    lines.append(f"发送 {_cmd('/', '星海点位')} <点位名> 查看详情")
    return "\n".join(lines)


# ------------------------------------------------------------------ 物种


def species_text(data: StarSeaData, species: Species) -> str:
    tags = [species.kind_name or species.kind, f"{grade_word(species.grade)}品质"]
    if species.islet_specialty:
        tags.append("星屿特产")
    lines = [species.label, " · ".join(tags)]
    if species.detail:
        lines.append(f"详情：{species.detail.strip()}")

    places = data.points_with_species(species.id)
    if places:
        lines.append(f"出现在 {len(places)} 个点位：")
        for sea_map, point in places:
            lines.append(f"· {point.name}（{sea_map.display_name}）")
    else:
        lines.append("暂时没有点位收录这个物种。")
    return "\n".join(lines)


# ------------------------------------------------------------------ 搜索


def search_text(data: StarSeaData, hits: Sequence[PointHit], query: str, limit: int = 12) -> str:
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
    lines.append(f"发送 {_cmd('/', '星海点位')} <点位名> 查看详情")
    return "\n".join(lines)


def not_found_text(query: str, suggestions: Sequence[str]) -> str:
    lines = [f"没找到和「{query}」有关的区域 / 点位 / 物种。"]
    if suggestions:
        lines.append("是不是在找：" + "、".join(suggestions))
    lines.append(f"发送 {_cmd('/', '星海地图')} 看看有哪些区域")
    return "\n".join(lines)


def empty_text() -> str:
    return "布谷工具箱的星海地图还没有数据，等站点更新后再试吧。"
