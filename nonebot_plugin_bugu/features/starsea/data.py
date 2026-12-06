"""星海地图的数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple

from ...config import DEFAULT_API_BASE
from ...values import (
    absolute_url,
    as_float,
    as_int,
    as_int_list,
    as_str,
    as_str_list,
    grade_text,
)

POINT_ALIASES = {
    "H83": {
        "滩岸小憩之屿": ("海岸小憩之屿",),
        "湖心屿": ("转角湖心露屿",),
        "秋风屿": ("金秋麦浪之屿",),
        "篝夜屿": ("篝话之屿",),
        "灰矿屿": ("灰矿之屿",),
        "双滩屿": ("心海之屿",),
        "蒜园屿": ("识蒜之屿",),
        "竹夜屿": ("竹夜之屿",),
    },
    "T31": {
        "果园屿": ("火龙果乡之屿",),
        "夜岸屿": ("望洋之屿",),
        "矿谷屿": ("矿谷之屿",),
        "高瀑屿": ("流瀑之屿",),
        "小罐屿": ("陶罐之屿",),
        "掌刺屿": ("仙人忘星之屿",),
        "栅栏屿": ("栅栏小圈之屿",),
        "陶罐花池露屿": ("陶罐花池之屿",),
    },
}

TREE_PRODUCTS = {"竹子": "竹笋", "仙人掌": "仙人掌果"}
SNOW_SEASON_NOTE = "国服首期沐雪季于 2026-12-11 开放。点位和产出为连接测试记录，公测实况待核对。"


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
        return self.display_name or self.name

    @property
    def grade_label(self) -> str:
        return grade_text(self.grade)


@dataclass
class SeaType:
    code: str
    name: str
    special: bool
    icon: str


@dataclass
class Encounter:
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
    aliases: List[str] = field(default_factory=list)
    products: List[str] = field(default_factory=list)

    @property
    def is_station(self) -> bool:
        return self.type == "Station"


@dataclass
class SeaMap:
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
    maps: List[SeaMap]
    species: Dict[int, Species]
    types: List[SeaType] = field(default_factory=list)
    assets: Dict[str, str] = field(default_factory=dict)
    fetched_at: float = 0.0

    def species_of(self, point: SeaPoint) -> List[Species]:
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
        for sea_map in self.maps:
            if sea_map.code.casefold() == wanted:
                return sea_map
        return None

    def iter_points(self) -> Iterator[Tuple[SeaMap, SeaPoint]]:
        for sea_map in self.maps:
            for point in sea_map.points:
                yield sea_map, point

    def points_with_species(self, species_id: int) -> List[Tuple[SeaMap, SeaPoint]]:
        return [(m, p) for m, p in self.iter_points() if species_id in p.species_ids]

    @property
    def species_count(self) -> int:
        return len(self.species)

    @property
    def point_count(self) -> int:
        return sum(len(m.points) for m in self.maps)


def parse_species(raw: Dict[str, Any], base: str) -> Species:
    return Species(
        id=as_int(raw.get("id")),
        name=as_str(raw.get("name")),
        kind=as_str(raw.get("kind")),
        kind_name=as_str(raw.get("kindName")) or as_str(raw.get("kind")),
        display_name=as_str(raw.get("displayName")) or as_str(raw.get("name")),
        grade=as_str(raw.get("grade")).upper(),
        islet_specialty=bool(raw.get("isletSpecialty")),
        detail=as_str(raw.get("detail")),
        icon=absolute_url(base, as_str(raw.get("icon"))),
        has_icon=bool(raw.get("hasIcon", True)),
        sort=as_int(raw.get("sort")),
        kind_note=as_str(raw.get("kindNote")),
        flower_family=as_str(raw.get("flowerFamily")),
        flower_color=as_str(raw.get("flowerColor")),
        flower_state=None if raw.get("flowerState") is None else as_int(raw.get("flowerState"), -1),
        flower_state_name=as_str(raw.get("flowerStateName")),
        flower_state_note=as_str(raw.get("flowerStateNote")),
    )


def parse_point(raw: Dict[str, Any], base: str) -> SeaPoint:
    return SeaPoint(
        name=as_str(raw.get("name")),
        type=as_str(raw.get("type")),
        type_name=as_str(raw.get("typeName")),
        type_icon=absolute_url(base, as_str(raw.get("typeIcon"))),
        special=bool(raw.get("special")),
        x=as_float(raw.get("x")),
        y=as_float(raw.get("y")),
        species_ids=as_int_list(raw.get("speciesIds")),
        creatures=as_str_list(raw.get("creatures")),
        trees=as_str_list(raw.get("trees")),
        flowers=as_str_list(raw.get("flowers")),
        specialty=as_str(raw.get("specialty")) or None,
        header=absolute_url(base, as_str(raw.get("header"))),
        note=as_str(raw.get("note")),
        hide_flower_state=bool(raw.get("hideFlowerState")),
        aliases=as_str_list(raw.get("aliases")),
    )


def parse_map(raw: Dict[str, Any], base: str) -> SeaMap:
    encounters = [
        Encounter(
            name=as_str(item.get("name")),
            avatar=absolute_url(base, as_str(item.get("avatar"))),
        )
        for item in raw.get("encounters") or []
        if isinstance(item, dict)
    ]
    return SeaMap(
        code=as_str(raw.get("code")),
        name=as_str(raw.get("name")),
        note=as_str(raw.get("note")),
        image=absolute_url(base, as_str(raw.get("image"))),
        thumb=absolute_url(base, as_str(raw.get("thumb"))),
        offset_x=as_int(raw.get("offsetX")),
        offset_y=as_int(raw.get("offsetY")),
        points=[parse_point(p, base) for p in raw.get("points") or [] if isinstance(p, dict)],
        encounters=encounters,
    )


def parse_starsea(payload: Dict[str, Any], base: str) -> StarSeaData:
    """解析 ``/api/starsea``；结构不对时抛 ``ValueError``（由 api 层转成友好提示）。"""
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
            code=as_str(item.get("code")),
            name=as_str(item.get("name")),
            special=bool(item.get("special")),
            icon=absolute_url(base, as_str(item.get("icon"))),
        )
        for item in payload.get("types") or []
        if isinstance(item, dict)
    ]

    assets = {
        as_str(key): absolute_url(base, as_str(value))
        for key, value in (payload.get("assets") or {}).items()
        if isinstance(value, str)
    }

    data = StarSeaData(
        maps=[parse_map(m, base) for m in raw_maps if isinstance(m, dict)],
        species=species,
        types=types,
        assets=assets,
    )
    if base.rstrip("/") == DEFAULT_API_BASE:
        _apply_islet_updates(data)
    return data


def _apply_islet_updates(data: StarSeaData) -> None:
    trees = {species.name: species.id for species in data.species.values() if species.kind == "树木"}
    for sea_map in data.maps:
        if sea_map.code == "H84" and not sea_map.note:
            sea_map.note = SNOW_SEASON_NOTE
        aliases = POINT_ALIASES.get(sea_map.code, {})
        for point in sea_map.points:
            for current, alternatives in aliases.items():
                names = (current, *alternatives)
                if point.name in names:
                    point.aliases = list(dict.fromkeys([*point.aliases, *(name for name in names if name != point.name)]))
                    break
            if sea_map.code == "H83" and point.name in {"灰矿屿", "灰矿之屿"} and {"苹果树", "李树"} <= trees.keys():
                point.trees = ["李树" if tree == "苹果树" else tree for tree in point.trees]
                point.species_ids = list(dict.fromkeys(
                    trees["李树"] if item == trees["苹果树"] else item for item in point.species_ids
                ))
            point.products = [TREE_PRODUCTS[tree] for tree in point.trees if tree in TREE_PRODUCTS]
