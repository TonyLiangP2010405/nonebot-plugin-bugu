"""菜谱（``/api/bootstrap``）的数据模型。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from ...values import absolute_url, as_int, as_optional_int, as_str, as_str_list, clean_text
from .catalog import complete_recipes


@dataclass
class Ingredient:
    """一个食材槽；``icons`` 有两个时表示「A/B 二选一」。"""

    names: List[str]
    label: str
    quality: str
    icons: List[str]
    note: str
    placeholder: bool

    @property
    def is_pair(self) -> bool:
        return len(self.icons) > 1


@dataclass
class Kitchen:
    name: str
    icon: str
    specified: bool


@dataclass
class Buff:
    name: str
    tier: str
    label: str
    icon: str
    description: str
    effect_label: str
    effect_text: str
    effect_raw: str
    tiers: List[str]
    tier_values: List[Tuple[str, str, str]]


@dataclass
class NeighborRef:
    name: str
    icon: str


@dataclass
class Recipe:
    number: int
    name: str
    specified: bool
    description: str
    sources: List[str]
    quality: str
    panel_color: str
    type: str
    type_icon: str
    level: Optional[int]
    level_text: str
    food_tags: List[str]
    cuisine: str
    kitchen: Optional[Kitchen]
    strength: Optional[int]
    buff: Optional[Buff]
    neighbor: Optional[NeighborRef]
    is_miracle: bool
    miracle_label: str
    dish: str
    dish_placeholder: bool
    dish_tint: str
    ingredients: List[Ingredient]
    incomplete: bool
    incomplete_notice: str
    search_name: str
    search_number: str
    ingredient_tokens: List[str]

    @property
    def display_name(self) -> str:
        return self.name or "？？？"

    @property
    def number_text(self) -> str:
        return f"{self.number:03d}"


@dataclass
class FilterOption:
    value: str
    count: int
    icon: str


@dataclass
class RecipeBook:
    recipes: List[Recipe]
    filters: Dict[str, List[FilterOption]] = field(default_factory=dict)
    aliases: Dict[str, str] = field(default_factory=dict)
    ingredient_notes: Dict[str, str] = field(default_factory=dict)
    buffs: Dict[str, Buff] = field(default_factory=dict)
    quality_colors: Dict[str, str] = field(default_factory=dict)
    assets: Dict[str, Any] = field(default_factory=dict)
    version: str = ""

    def by_number(self, number: int) -> Optional[Recipe]:
        for recipe in self.recipes:
            if recipe.number == number:
                return recipe
        return None

    def find_exact(self, query: str) -> Optional[Recipe]:
        """按菜名或编号精确找。"""
        text = (query or "").strip()
        if not text:
            return None
        if text.isdigit():
            found = self.by_number(int(text))
            if found is not None:
                return found
        folded = text.casefold()
        for recipe in self.recipes:
            if recipe.display_name.casefold() == folded:
                return recipe
        return None

    def filter_options(self) -> Dict[str, List[FilterOption]]:
        return self.filters

    def filter_value(self, token: str) -> Optional[Tuple[str, str]]:
        """判断一个词是不是筛选值，返回 ``(筛选器 key, 值)``。"""
        text = (token or "").strip()
        if not text:
            return None
        for key, options in self.filters.items():
            for option in options:
                if option.value == text:
                    return key, option.value
        return None

    @property
    def count(self) -> int:
        return len(self.recipes)


def _parse_buff(raw: Any, base: str) -> Optional[Buff]:
    if not isinstance(raw, dict) or not raw.get("name"):
        return None
    detail = raw.get("detail") if isinstance(raw.get("detail"), dict) else {}
    tier_values = []
    for item in detail.get("tierValues") or []:
        if isinstance(item, dict):
            tier_values.append(
                (as_str(item.get("tier")), as_str(item.get("value")), as_str(item.get("suffix")))
            )
    return Buff(
        name=as_str(raw.get("name")),
        tier=as_str(raw.get("tier")),
        label=as_str(raw.get("label")) or as_str(raw.get("name")),
        icon=absolute_url(base, as_str(raw.get("icon"))),
        description=clean_text(detail.get("description")),
        effect_label=as_str(detail.get("effectLabel")),
        effect_text=as_str(detail.get("effectText")),
        effect_raw=as_str(detail.get("effectRaw")),
        tiers=as_str_list(detail.get("tiers")),
        tier_values=tier_values,
    )


def _parse_ingredient(raw: Dict[str, Any], base: str) -> Ingredient:
    icons = [absolute_url(base, icon) for icon in as_str_list(raw.get("icons"))]
    names = as_str_list(raw.get("names")) or [as_str(raw.get("label"))]
    return Ingredient(
        names=names,
        label=as_str(raw.get("label")) or (names[0] if names else ""),
        quality=as_str(raw.get("quality")).upper(),
        icons=icons,
        note=clean_text(raw.get("note")),
        placeholder=bool(raw.get("placeholder")),
    )


def parse_recipe(raw: Dict[str, Any], base: str) -> Recipe:
    kitchen_raw = raw.get("kitchen")
    kitchen = None
    if isinstance(kitchen_raw, dict) and kitchen_raw.get("name"):
        kitchen = Kitchen(
            name=as_str(kitchen_raw.get("name")),
            icon=absolute_url(base, as_str(kitchen_raw.get("icon"))),
            specified=bool(kitchen_raw.get("specified")),
        )

    neighbor_raw = raw.get("neighbor")
    neighbor = None
    if isinstance(neighbor_raw, dict) and neighbor_raw.get("name"):
        neighbor = NeighborRef(
            name=as_str(neighbor_raw.get("name")),
            icon=absolute_url(base, as_str(neighbor_raw.get("icon"))),
        )

    search = raw.get("search") if isinstance(raw.get("search"), dict) else {}

    return Recipe(
        number=as_int(raw.get("number")),
        name=as_str(raw.get("name")),
        specified=bool(raw.get("nameSpecified", True)),
        description=clean_text(raw.get("descriptionText")) or clean_text(raw.get("description")),
        sources=[clean_text(s) for s in raw.get("sources") or [] if clean_text(s)],
        quality=as_str(raw.get("quality")).upper(),
        panel_color=as_str(raw.get("panelColor")) or "#9CC2C2",
        type=as_str(raw.get("type")),
        type_icon=absolute_url(base, as_str(raw.get("typeIcon"))),
        level=as_optional_int(raw.get("level")),
        level_text=as_str(raw.get("levelText")),
        food_tags=as_str_list(raw.get("foodTags")),
        cuisine=as_str(raw.get("cuisine")),
        kitchen=kitchen,
        strength=as_optional_int(raw.get("strength")),
        buff=_parse_buff(raw.get("buff"), base),
        neighbor=neighbor,
        is_miracle=bool(raw.get("isMiracle")),
        miracle_label=as_str(raw.get("miracleLabel")),
        dish=absolute_url(base, as_str(raw.get("dish"))),
        dish_placeholder=bool(raw.get("dishPlaceholder")),
        dish_tint=as_str(raw.get("dishTint")) or "#9CC2C2",
        ingredients=[
            _parse_ingredient(item, base)
            for item in raw.get("ingredients") or []
            if isinstance(item, dict)
        ],
        incomplete=bool(raw.get("incomplete")),
        incomplete_notice=clean_text(raw.get("incompleteNotice")),
        search_name=as_str(search.get("name")) or as_str(raw.get("nameText")),
        search_number=as_str(search.get("number")) or str(as_int(raw.get("number"))),
        ingredient_tokens=as_str_list(search.get("ingredientTokens")),
    )


def _parse_filters(raw: Any, base: str) -> Dict[str, List[FilterOption]]:
    out: Dict[str, List[FilterOption]] = {}
    if not isinstance(raw, dict):
        return out
    for key, options in raw.items():
        items: List[FilterOption] = []
        for option in options or []:
            if not isinstance(option, dict):
                continue
            items.append(
                FilterOption(
                    value=as_str(option.get("value")),
                    count=as_int(option.get("count")),
                    icon=absolute_url(base, as_str(option.get("icon"))),
                )
            )
        out[key] = items
    return out


def _update_filters(book: RecipeBook) -> None:
    counts = {
        "type": Counter(recipe.type for recipe in book.recipes),
        "quality": Counter(recipe.quality for recipe in book.recipes),
        "cuisine": Counter(recipe.cuisine for recipe in book.recipes),
        "foodTag": Counter(tag for recipe in book.recipes for tag in recipe.food_tags),
        "kitchen": Counter(
            recipe.kitchen.name for recipe in book.recipes if recipe.kitchen and recipe.kitchen.specified
        ),
        "buff": Counter(recipe.buff.name for recipe in book.recipes if recipe.buff),
    }
    for key, values in counts.items():
        icons = {option.value: option.icon for option in book.filters.get(key, [])}
        book.filters[key] = [
            FilterOption(value=value, count=count, icon=icons.get(value, ""))
            for value, count in values.items()
            if value
        ]


def parse_recipes(payload: Dict[str, Any], base: str) -> RecipeBook:
    """解析 ``/api/bootstrap``。"""
    if not isinstance(payload, dict):
        raise ValueError("接口返回的不是 JSON 对象")
    raw_recipes = payload.get("recipes")
    if not isinstance(raw_recipes, list) or not raw_recipes:
        raise ValueError("接口没有返回任何菜谱")

    reference = payload.get("reference") if isinstance(payload.get("reference"), dict) else {}
    design = payload.get("design") if isinstance(payload.get("design"), dict) else {}

    ingredient_notes: Dict[str, str] = {}
    for key, value in (reference.get("ingredientNotes") or {}).items():
        ingredient_notes[as_str(key)] = clean_text(value)

    aliases: Dict[str, str] = {}
    for key, value in (reference.get("searchAliases") or {}).items():
        aliases[as_str(key)] = as_str(value)

    buffs: Dict[str, Buff] = {}
    for key, value in (reference.get("buffs") or {}).items():
        parsed = _parse_buff({"name": key, **value} if isinstance(value, dict) else value, base)
        if parsed is not None:
            buffs[parsed.name] = parsed

    quality_colors = {
        as_str(key): as_str(value)
        for key, value in (reference.get("qualityColors") or {}).get("ingredient", {}).items()
    } if isinstance((reference.get("qualityColors") or {}).get("ingredient"), dict) else {}

    assets: Dict[str, Any] = {}
    for key, value in (design.get("assets") or {}).items():
        if isinstance(value, str):
            assets[as_str(key)] = absolute_url(base, value)
        elif isinstance(value, dict):
            assets[as_str(key)] = {
                k: absolute_url(base, as_str(v)) for k, v in value.items() if isinstance(v, str)
            }

    rows, completed = complete_recipes(payload, [row for row in raw_recipes if isinstance(row, dict)])
    book = RecipeBook(
        recipes=[parse_recipe(row, base) for row in rows],
        filters=_parse_filters(payload.get("filters"), base),
        aliases=aliases,
        ingredient_notes=ingredient_notes,
        buffs=buffs,
        quality_colors=quality_colors,
        assets=assets,
        version=as_str(payload.get("version")),
    )
    if completed:
        book.aliases.setdefault("鸡蛋", "蛋")
        book.aliases.setdefault("牛奶", "奶")
        _update_filters(book)
    return book
