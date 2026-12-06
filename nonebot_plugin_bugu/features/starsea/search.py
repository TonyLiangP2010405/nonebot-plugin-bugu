"""查询逻辑：区域 / 点位 / 物种 / 跨区域搜索。

搜索规则照搬站点「星海地图」页面的搜索框：

* 物种名包含关键词，或
* 物种大类命中（``鱼`` 能搜到河鱼 / 海鱼，``生物`` 能搜到昆虫 / 河鱼 / 海鱼 / 海岸生物），或
* 点位名包含关键词

命中物种多的点位排前面，纯点位名命中的排后面。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .data import SeaMap, SeaPoint, Species, StarSeaData

# 口语别名 → 正式大类名（跟站点 starsea.js 的 KIND_ALIAS 一致）
KIND_ALIAS: Dict[str, Sequence[str]] = {
    "生物": ("昆虫", "河鱼", "海鱼", "海岸生物"),
    "动物": ("昆虫", "河鱼", "海鱼", "海岸生物"),
    "鱼": ("河鱼", "海鱼"),
    "鱼类": ("河鱼", "海鱼"),
    "虫": ("昆虫",),
    "昆虫": ("昆虫",),
    "树": ("树木",),
    "树木": ("树木",),
    "花": ("鲜花",),
    "花卉": ("鲜花",),
    "鲜花": ("鲜花",),
    "灌木": ("灌木丛",),
    "灌木丛": ("灌木丛",),
    "灌丛": ("灌木丛",),
    "bushes": ("灌木丛",),
    "矿": ("矿产",),
    "矿石": ("矿产",),
    "作物": ("特产",),
    "蔬菜": ("特产",),
    "特产": ("特产",),
}

_SPACE_RE = re.compile(r"[\s\u3000]+")


def fold(text: str) -> str:
    """统一大小写 / 空白，便于比较。"""
    return _SPACE_RE.sub("", (text or "")).casefold()


def split_region_prefix(query: str) -> Tuple[str, str]:
    """把「H83 迷途小屋之屿」拆成 (区域, 点位)；没有区域前缀就返回 ("", query)。"""
    parts = (query or "").strip().split(None, 1)
    if len(parts) == 2 and parts[0]:
        return parts[0], parts[1].strip()
    return "", (query or "").strip()


@dataclass
class PointHit:
    """一条点位命中。"""

    map_code: str
    map_name: str
    point: SeaPoint
    matched: List[str] = field(default_factory=list)
    name_hit: bool = False


@dataclass
class Resolution:
    """一条命令参数的解析结果。

    ``kind`` 取值：``map`` / ``point`` / ``species`` / ``search`` / ``none``。
    """

    kind: str
    query: str
    maps: List[SeaMap] = field(default_factory=list)
    points: List[Tuple[SeaMap, SeaPoint]] = field(default_factory=list)
    species: List[Species] = field(default_factory=list)
    hits: List[PointHit] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)


# ------------------------------------------------------------------ 基础匹配


def match_kinds(data: StarSeaData, query: str) -> Set[str]:
    """关键词命中的大类名集合。"""
    q = fold(query)
    if not q:
        return set()
    kinds: Set[str] = set()
    for species in data.species.values():
        if q and q in fold(species.kind):
            kinds.add(species.kind)
    for alias, names in KIND_ALIAS.items():
        if fold(alias) == q:
            kinds.update(names)
    return kinds


def find_maps(data: StarSeaData, query: str) -> List[SeaMap]:
    """按代号或区域名找地图，精确优先。"""
    q = fold(query)
    if not q:
        return []
    exact = [m for m in data.maps if fold(m.code) == q or fold(m.name) == q]
    if exact:
        return exact
    return [m for m in data.maps if q in fold(m.name) or q in fold(m.code)]


def find_species(data: StarSeaData, query: str) -> List[Species]:
    """按物种名找物种，精确优先，其次包含。"""
    q = fold(query)
    if not q:
        return []
    exact = [sp for sp in data.species.values() if fold(sp.name) == q or fold(sp.display_name) == q]
    if exact:
        return exact
    contains = [
        sp
        for sp in data.species.values()
        if q in fold(sp.name) or q in fold(sp.display_name) or q in fold(sp.kind_name)
    ]
    contains.sort(key=lambda sp: (len(sp.name), sp.kind, sp.sort))
    return contains


def find_points(data: StarSeaData, query: str) -> List[Tuple[SeaMap, SeaPoint]]:
    """按点位名找点位；支持「区域 点位名」限定。

    顺序：完全同名 → 包含 → 模糊近似。
    """
    region_query, name_query = split_region_prefix(query)
    if not name_query:
        return []

    candidates: List[Tuple[SeaMap, SeaPoint]] = list(data.iter_points())
    if region_query:
        maps = find_maps(data, region_query)
        if not maps:
            # 用户指定了区域却找不到，别跨区域乱给结果
            return []
        allowed = {m.code for m in maps}
        candidates = [(m, p) for m, p in candidates if m.code in allowed]

    q = fold(name_query)
    exact = [(m, p) for m, p in candidates if fold(p.name) == q]
    if exact:
        return exact
    alias_hits = [(m, p) for m, p in candidates if any(fold(name) == q for name in p.aliases)]
    if alias_hits:
        return alias_hits
    contains = [(m, p) for m, p in candidates if any(q in fold(name) for name in (p.name, *p.aliases))]
    if contains:
        return contains

    # 模糊匹配：手打错别字的兜底
    names = {p.name for _, p in candidates}
    close = get_close_matches(name_query, list(names), n=5, cutoff=0.45)
    if close:
        return [(m, p) for m, p in candidates if p.name in close]
    return []


def search_points(data: StarSeaData, query: str, limit: Optional[int] = None) -> List[PointHit]:
    """跨区域搜索：物种名 / 大类 / 点位名。"""
    q = fold(query)
    if not q:
        return []
    kinds = match_kinds(data, query)

    hits: List[PointHit] = []
    for sea_map, point in data.iter_points():
        matched: List[str] = []
        for species in data.species_of(point):
            if q in fold(species.label) or species.kind in kinds:
                matched.append(species.label)
        for product in point.products:
            if (q in fold(product) or "特产" in kinds) and product not in matched:
                matched.append(product)
        name_hit = any(q in fold(name) for name in (point.name, *point.aliases))
        if not matched and not name_hit:
            continue
        hits.append(
            PointHit(
                map_code=sea_map.code,
                map_name=sea_map.display_name,
                point=point,
                matched=matched,
                name_hit=name_hit,
            )
        )

    hits.sort(
        key=lambda h: (
            -len(h.matched),
            0 if h.name_hit else 1,
            h.map_name,
            h.point.name,
        )
    )
    if limit is not None and limit > 0:
        return hits[:limit]
    return hits


def suggest(data: StarSeaData, query: str, count: int = 5) -> List[str]:
    """没命中时给几个相近的点位名。"""
    names = [p.name for _, p in data.iter_points()]
    if not names:
        return []
    return get_close_matches(query, names, n=count, cutoff=0.35)


# ------------------------------------------------------------------ 智能解析


def resolve_query(data: StarSeaData, query: str, *, limit: int = 12) -> Resolution:
    """按「区域 → 点位 → 物种 → 大类 → 搜索」的顺序解析一句话。"""
    query = (query or "").strip()
    result = Resolution(kind="none", query=query)
    if not query:
        return result

    maps = find_maps(data, query)
    if maps:
        result.kind = "map"
        result.maps = maps
        return result

    points = find_points(data, query)
    if points:
        exact = [item for item in points if fold(item[1].name) == fold(query)]
        chosen = exact or points
        if len(chosen) == 1:
            result.kind = "point"
            result.points = chosen
            return result
        result.kind = "search"
        result.hits = search_points(data, query, limit=None)
        if result.hits:
            return result
        result.points = chosen
        return result

    species = find_species(data, query)
    exact_species = [sp for sp in species if fold(sp.name) == fold(query) or fold(sp.display_name) == fold(query)]
    if exact_species:
        result.kind = "species"
        result.species = exact_species
        result.hits = search_points(data, query, limit=None)
        return result

    hits = search_points(data, query, limit=None)
    if hits:
        result.kind = "search"
        result.hits = hits[:limit] if limit else hits
        return result

    if len(species) == 1:
        result.kind = "species"
        result.species = species
        return result

    if species:
        result.kind = "search"
        result.hits = search_points(data, query, limit=limit)
        return result

    result.suggestions = suggest(data, query)
    return result
