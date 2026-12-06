"""鲜花培育（``/api/flowers``）的数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ...values import absolute_url, as_int, as_str, clean_text


@dataclass
class Flower:
    id: int
    name: str
    species: str
    color: str
    grade: str
    area: str
    sort: int
    icon: str
    has_icon: bool

    @property
    def colors(self) -> List[str]:
        """颜色字段可能是「白色,粉色」这种多色写法。"""
        return [part.strip() for part in self.color.replace("，", ",").split(",") if part.strip()]


@dataclass
class FlowerRecipe:
    id: int
    species: str
    parent1: str
    parent2: str
    result: str
    grade: str
    sort: int

    @property
    def is_self_cross(self) -> bool:
        return self.parent1 == self.parent2


@dataclass
class FlowerSpecies:
    name: str
    count: int


@dataclass
class FlowerBook:
    species: List[FlowerSpecies]
    flowers: List[Flower]
    recipes: List[FlowerRecipe]
    grades: List[str] = field(default_factory=list)
    parent_notes: Dict[str, str] = field(default_factory=dict)

    # ------------------------------------------------------------ 查询

    def flowers_of(self, species: str) -> List[Flower]:
        return sorted(
            (f for f in self.flowers if f.species == species),
            key=lambda f: (f.sort, f.name),
        )

    def recipes_of(self, species: str) -> List[FlowerRecipe]:
        return sorted(
            (r for r in self.recipes if r.species == species),
            key=lambda r: (r.sort, r.id),
        )

    def find_flower(self, name: str) -> Optional[Flower]:
        for flower in self.flowers:
            if flower.name == name:
                return flower
        return None

    def species_of_flower(self, name: str) -> Optional[str]:
        flower = self.find_flower(name)
        return flower.species if flower else None

    def find_species(self, query: str) -> Optional[str]:
        """按品种名找；也允许直接给花名（自动归到它所属的品种）。"""
        text = (query or "").strip()
        if not text:
            return None
        for item in self.species:
            if item.name == text:
                return item.name
        for item in self.species:
            if text in item.name:
                return item.name
        return self.species_of_flower(text)

    def parent_recipe(self, name: str) -> Optional[FlowerRecipe]:
        for recipe in self.recipes:
            if recipe.result == name:
                return recipe
        return None

    def child_recipes(self, name: str) -> List[FlowerRecipe]:
        return [r for r in self.recipes if name in (r.parent1, r.parent2)]

    def area_of(self, species: str) -> str:
        """品种产地：花表里的 area（如「星海花种·禾夏H83区」）。"""
        for flower in self.flowers_of(species):
            if flower.area:
                return flower.area
        return ""

    def is_star_seed(self, species: str) -> bool:
        area = self.area_of(species)
        return area.startswith("星海花种") or "星屿特产" in area

    def growing_note(self, species: str) -> str:
        if species == "冰凌花" and self.is_star_seed(species):
            return "基础花株和花种来自沐雪季星屿，12 月 11 日开放后继续核对。"
        if self.is_star_seed(species):
            return "基础花株和花种来自对应星屿探索。"
        if self.area_of(species):
            return "基础花可在对应地区采集，花种获取以游戏内商店为准。"
        return "产地、亲本及花种获取途径待核实。"


def parse_flowers(payload: Dict[str, Any], base: str) -> FlowerBook:
    if not isinstance(payload, dict):
        raise ValueError("接口返回的不是 JSON 对象")
    if payload.get("ready") is False:
        raise ValueError("站点上的鲜花数据还没建好")
    raw_flowers = payload.get("flowers")
    if not isinstance(raw_flowers, list) or not raw_flowers:
        raise ValueError("接口没有返回任何鲜花")

    species = [
        FlowerSpecies(name=clean_text(item.get("name")), count=as_int(item.get("count")))
        for item in payload.get("species") or []
        if isinstance(item, dict) and clean_text(item.get("name"))
    ]

    flowers = [
        Flower(
            id=as_int(item.get("id")),
            name=clean_text(item.get("name")),
            species=clean_text(item.get("species")),
            color=clean_text(item.get("color")),
            grade=as_str(item.get("grade")).upper(),
            area=clean_text(item.get("area")),
            sort=as_int(item.get("sort")),
            icon=absolute_url(base, as_str(item.get("icon"))),
            has_icon=bool(item.get("hasIcon", True)),
        )
        for item in raw_flowers
        if isinstance(item, dict) and clean_text(item.get("name"))
    ]

    recipes = [
        FlowerRecipe(
            id=as_int(item.get("id")),
            species=clean_text(item.get("species")),
            parent1=clean_text(item.get("parent1")),
            parent2=clean_text(item.get("parent2")),
            result=clean_text(item.get("result")),
            grade=as_str(item.get("grade")).upper(),
            sort=as_int(item.get("sort")),
        )
        for item in payload.get("recipes") or []
        if isinstance(item, dict) and clean_text(item.get("result"))
    ]

    return FlowerBook(
        species=species,
        flowers=flowers,
        recipes=recipes,
        grades=[as_str(g) for g in payload.get("grades") or []],
    )
