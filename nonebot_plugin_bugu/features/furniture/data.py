"""家具图鉴的数据模型与快照解析。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ...values import absolute_url, as_int, as_str, clean_text


@dataclass
class Furniture:
    id: int
    name: str
    category: str
    quality: str
    sub_type: str
    series_name: str
    description: str
    colors: List[str]
    materials: List[str]
    acquire_method: str
    icon: str

    @property
    def number_text(self) -> str:
        return f"{self.id:03d}"


@dataclass
class FilterOption:
    value: str
    count: int


@dataclass
class FurnitureBook:
    furniture: List[Furniture]
    filters: Dict[str, List[FilterOption]] = field(default_factory=dict)
    version: str = ""

    @property
    def count(self) -> int:
        return len(self.furniture)

    def by_id(self, number: int) -> Optional[Furniture]:
        for item in self.furniture:
            if item.id == number:
                return item
        return None

    def find_exact(self, query: str) -> Optional[Furniture]:
        text = (query or "").strip()
        if not text:
            return None
        if text.isdigit():
            return self.by_id(int(text))
        folded = text.casefold()
        for item in self.furniture:
            if item.name.casefold() == folded:
                return item
        return None

    def filter_options(self) -> Dict[str, List[FilterOption]]:
        return self.filters


def _split_values(value: Any) -> List[str]:
    return [part.strip() for part in as_str(value).replace("，", ",").split(",") if part.strip()]


def _parse_item(raw: Dict[str, Any], base: str) -> Furniture:
    return Furniture(
        id=as_int(raw.get("id")),
        name=clean_text(raw.get("name")),
        category=clean_text(raw.get("category")),
        quality=clean_text(raw.get("quality")),
        sub_type=clean_text(raw.get("subType")),
        series_name=clean_text(raw.get("seriesName")),
        description=clean_text(raw.get("description")),
        colors=_split_values(raw.get("colorName")),
        materials=_split_values(raw.get("materialName")),
        acquire_method=clean_text(raw.get("acquireMethod")),
        icon=absolute_url(base, as_str(raw.get("iconUrl"))),
    )


def _filter_options(items: List[Furniture]) -> Dict[str, List[FilterOption]]:
    counts = {
        "category": Counter(item.category for item in items if item.category),
        "quality": Counter(item.quality for item in items if item.quality),
        "subType": Counter(item.sub_type for item in items if item.sub_type),
        "series": Counter(item.series_name for item in items if item.series_name),
        "material": Counter(value for item in items for value in item.materials),
        "color": Counter(value for item in items for value in item.colors),
    }
    return {
        key: [FilterOption(value=value, count=count) for value, count in values.items()]
        for key, values in counts.items()
    }


def parse_furniture(payload: Dict[str, Any], base: str) -> FurnitureBook:
    if not isinstance(payload, dict):
        raise ValueError("接口返回的不是 JSON 对象")
    raw_items = payload.get("furniture")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("接口没有返回任何家具")

    items = [
        _parse_item(raw, base)
        for raw in raw_items
        if isinstance(raw, dict) and clean_text(raw.get("name"))
    ]
    if not items:
        raise ValueError("接口没有返回任何有名称的家具")
    return FurnitureBook(
        furniture=items,
        filters=_filter_options(items),
        version=as_str(payload.get("snapshotDate") or payload.get("version")),
    )
