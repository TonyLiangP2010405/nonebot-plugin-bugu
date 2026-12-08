"""家具名称与属性的组合搜索。"""

from __future__ import annotations

from typing import List

from .data import Furniture, FurnitureBook


def _search_text(item: Furniture) -> str:
    values = [
        str(item.id),
        item.name,
        item.category,
        item.quality,
        item.sub_type,
        item.series_name,
        item.description,
        item.acquire_method,
        *item.colors,
        *item.materials,
    ]
    return " ".join(values).casefold()


def search(book: FurnitureBook, query: str) -> List[Furniture]:
    tokens = (query or "").casefold().split()
    if not tokens:
        return list(book.furniture)
    return [item for item in book.furniture if all(token in _search_text(item) for token in tokens)]
