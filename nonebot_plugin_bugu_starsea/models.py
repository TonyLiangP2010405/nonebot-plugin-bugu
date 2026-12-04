"""数据模型：把 ``/api/starsea`` 的 JSON 收成好用的对象。

接口字段用驼峰，这里统一转成下划线命名；所有字段都做了兜底，
上游哪天多给 / 少给字段也不会把插件打挂。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple

# 品质档 → 中文（沿用站点说法：S 金 / A 紫 / B 蓝 / C 普通）
GRADE_TEXT = {
    "S": "金色",
    "A": "紫色",
    "B": "蓝色",
    "C": "普通",
}


def grade_text(grade: str) -> str:
    """品质代号 → 「金色」这种口语说法。"""
    return GRADE_TEXT.get((grade or "").upper(), "未知")


def absolute_url(base: str, url: Optional[str]) -> str:
    """把接口里的相对图片地址拼成绝对地址。"""
    if not url:
        return ""
    if url.startswith(("http://", "https://")):
        return url
    base = base.rstrip("/")
    if url.startswith("/"):
        return base + url
    return f"{base}/{url}"


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value
    return str(value)


def _as_str_list(value: Any) -> List[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [_as_str(item) for item in value if _as_str(item)]


def _as_int_list(value: Any) -> List[int]:
    if not isinstance(value, (list, tuple)):
        return []
    out: List[int] = []
    for item in value:
        try:
            out.append(int(item))
        except (TypeError, ValueError):
            continue
    return out


@dataclass
class Species:
    """一个可采集物（昆虫 / 鱼 / 树木 / 鲜花 / 矿产 / 创想卡 / 种子……）。"""

    id: int
    name: str
    kind: str
    kind_name: str
    display_name: str
    grade: str
    islet_specialty: bool
    detail: str
    icon: str
    has_icon: bool
    sort: int
    kind_note: str = ""
    flower_family: str = ""
    flower_color: str = ""
    flower_state: Optional[int] = None
    flower_state_name: str = ""
    flower_state_note: str = ""

    @property
    def label(self) -> str:
        """界面上显示的名字（创想卡会带上「创想卡：」前缀）。"""
        return self.display_name or self.name

    @property
    def grade_label(self) -> str:
        return grade_text(self.grade)


@dataclass
class SeaType:
    """点位类型（传送点 / 星门 / 河鱼 / 昆虫 / 矿产……）。"""

    code: str
    name: str
    special: bool
    icon: str


@dataclass
class Encounter:
    """区域可初次偶遇的友邻。"""

    name: str
    avatar: str


@dataclass
class SeaPoint:
    """星海上的一个点位（采集点 / 传送点 / 星门）。"""

    name: str
    type: str
    type_name: str
    type_icon: str
    special: bool
    x: float
    y: float
    species_ids: List[int] = field(default_factory=list)
    creatures: List[str] = field(default_factory=list)
    trees: List[str] = field(default_factory=list)
    flowers: List[str] = field(default_factory=list)
    specialty: Optional[str] = None
    header: str = ""
    note: str = ""
    hide_flower_state: bool = False

    @property
    def is_station(self) -> bool:
        return self.type == "Station"


@dataclass
class SeaMap:
    """一张星海地图（一个区域）。"""

    code: str
    name: str
    note: str
    image: str
    thumb: str
    offset_x: int
    offset_y: int
    points: List[SeaPoint] = field(default_factory=list)
    encounters: List[Encounter] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        return self.name or self.code

    def ordered_points(self) -> List[SeaPoint]:
        """点位编号顺序：先按纵向分带（每 7%），带内从左到右。"""
        return sorted(self.points, key=lambda p: (round(p.y / 7), p.x))


@dataclass
class StarSeaData:
    """``/api/starsea`` 的完整快照。"""

    maps: List[SeaMap]
    species: Dict[int, Species]
    types: List[SeaType] = field(default_factory=list)
    assets: Dict[str, str] = field(default_factory=dict)
    fetched_at: float = 0.0

    # ---------------------------------------------------------------- 查询

    def species_of(self, point: SeaPoint) -> List[Species]:
        """点位上的物种，顺序沿用接口给的顺序（后端已按大类排好）。"""
        out: List[Species] = []
        for sid in point.species_ids:
            sp = self.species.get(sid)
            if sp is not None:
                out.append(sp)
        return out

    def groups_of(self, point: SeaPoint) -> List[Tuple[str, List[Species]]]:
        """按大类分组，保持首次出现的顺序。"""
        groups: List[Tuple[str, List[Species]]] = []
        index: Dict[str, List[Species]] = {}
        for sp in self.species_of(point):
            bucket = index.get(sp.kind)
            if bucket is None:
                bucket = []
                index[sp.kind] = bucket
                groups.append((sp.kind_name or sp.kind, bucket))
            bucket.append(sp)
        return groups

    def find_map(self, code: str) -> Optional[SeaMap]:
        wanted = (code or "").strip().casefold()
        for m in self.maps:
            if m.code.casefold() == wanted:
                return m
        return None

    def iter_points(self) -> Iterator[Tuple[SeaMap, SeaPoint]]:
        for m in self.maps:
            for p in m.points:
                yield m, p

    def points_with_species(self, species_id: int) -> List[Tuple[SeaMap, SeaPoint]]:
        return [(m, p) for m, p in self.iter_points() if species_id in p.species_ids]

    @property
    def species_count(self) -> int:
        return len(self.species)

    @property
    def point_count(self) -> int:
        return sum(len(m.points) for m in self.maps)


def parse_species(raw: Dict[str, Any], base: str) -> Species:
    raw_state = raw.get("flowerState")
    return Species(
        id=_as_int(raw.get("id")),
        name=_as_str(raw.get("name")),
        kind=_as_str(raw.get("kind")),
        kind_name=_as_str(raw.get("kindName")) or _as_str(raw.get("kind")),
        display_name=_as_str(raw.get("displayName")) or _as_str(raw.get("name")),
        grade=_as_str(raw.get("grade")).upper(),
        islet_specialty=bool(raw.get("isletSpecialty")),
        detail=_as_str(raw.get("detail")),
        icon=absolute_url(base, _as_str(raw.get("icon"))),
        has_icon=bool(raw.get("hasIcon", True)),
        sort=_as_int(raw.get("sort")),
        kind_note=_as_str(raw.get("kindNote")),
        flower_family=_as_str(raw.get("flowerFamily")),
        flower_color=_as_str(raw.get("flowerColor")),
        flower_state=None if raw_state is None else _as_int(raw_state, -1),
        flower_state_name=_as_str(raw.get("flowerStateName")),
        flower_state_note=_as_str(raw.get("flowerStateNote")),
    )


def parse_point(raw: Dict[str, Any], base: str) -> SeaPoint:
    return SeaPoint(
        name=_as_str(raw.get("name")),
        type=_as_str(raw.get("type")),
        type_name=_as_str(raw.get("typeName")),
        type_icon=absolute_url(base, _as_str(raw.get("typeIcon"))),
        special=bool(raw.get("special")),
        x=_as_float(raw.get("x")),
        y=_as_float(raw.get("y")),
        species_ids=_as_int_list(raw.get("speciesIds")),
        creatures=_as_str_list(raw.get("creatures")),
        trees=_as_str_list(raw.get("trees")),
        flowers=_as_str_list(raw.get("flowers")),
        specialty=_as_str(raw.get("specialty")) or None,
        header=absolute_url(base, _as_str(raw.get("header"))),
        note=_as_str(raw.get("note")),
        hide_flower_state=bool(raw.get("hideFlowerState")),
    )


def parse_map(raw: Dict[str, Any], base: str) -> SeaMap:
    encounters = [
        Encounter(
            name=_as_str(item.get("name")),
            avatar=absolute_url(base, _as_str(item.get("avatar"))),
        )
        for item in raw.get("encounters") or []
        if isinstance(item, dict)
    ]
    return SeaMap(
        code=_as_str(raw.get("code")),
        name=_as_str(raw.get("name")),
        note=_as_str(raw.get("note")),
        image=absolute_url(base, _as_str(raw.get("image"))),
        thumb=absolute_url(base, _as_str(raw.get("thumb"))),
        offset_x=_as_int(raw.get("offsetX")),
        offset_y=_as_int(raw.get("offsetY")),
        points=[parse_point(p, base) for p in raw.get("points") or [] if isinstance(p, dict)],
        encounters=encounters,
    )


def parse_starsea(payload: Dict[str, Any], base: str) -> StarSeaData:
    """解析接口返回；结构不对时抛 ``ValueError``（由 api 层转成友好提示）。"""
    if not isinstance(payload, dict):
        raise ValueError("接口返回的不是 JSON 对象")
    if not payload.get("ready", True):
        raise ValueError("站点上的星海地图还没建好数据")

    raw_maps = payload.get("maps")
    if not isinstance(raw_maps, list) or not raw_maps:
        raise ValueError("接口没有返回任何地图")

    species: Dict[int, Species] = {}
    for item in payload.get("species") or []:
        if not isinstance(item, dict):
            continue
        sp = parse_species(item, base)
        species[sp.id] = sp

    types = [
        SeaType(
            code=_as_str(item.get("code")),
            name=_as_str(item.get("name")),
            special=bool(item.get("special")),
            icon=absolute_url(base, _as_str(item.get("icon"))),
        )
        for item in payload.get("types") or []
        if isinstance(item, dict)
    ]

    assets = {
        _as_str(key): absolute_url(base, _as_str(value))
        for key, value in (payload.get("assets") or {}).items()
        if isinstance(value, str)
    }

    return StarSeaData(
        maps=[parse_map(m, base) for m in raw_maps if isinstance(m, dict)],
        species=species,
        types=types,
        assets=assets,
    )
