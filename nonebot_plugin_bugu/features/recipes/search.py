"""菜谱搜索与筛选。

规则对齐站点搜索框 + 顶部筛选器：

* 搜索：食材（支持别名，水果→水果类）、菜名、编号；
* 筛选：菜品类型 / 厨具 / 特殊效果 / 菜品特征（同一筛选器内是「或」，不同筛选器之间是「与」）；
* 一个查询里可以混着写：``/菜谱查 煮锅 苹果`` → 「用苹果做的煮锅菜谱」。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .data import Recipe, RecipeBook

FILTER_LABELS = {
    "type": "菜品类型",
    "kitchen": "厨具",
    "buff": "特殊效果",
    "foodTag": "菜品特征",
    "quality": "品质",
    "cuisine": "风味",
}

# 「食材」以外的命中原因，用来分组展示
REASON_LABELS = {
    "ingredient": "食材",
    "name": "菜名",
    "number": "编号",
    "filter": "筛选",
}


@dataclass
class RecipeHit:
    recipe: Recipe
    reasons: List[str] = field(default_factory=list)


@dataclass
class ParsedQuery:
    keywords: List[str] = field(default_factory=list)
    filters: Dict[str, Set[str]] = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return not self.keywords and not self.filters


def parse_query(book: RecipeBook, text: str) -> ParsedQuery:
    """把一句话拆成「关键词 + 筛选条件」。"""
    parsed = ParsedQuery()
    for token in (text or "").split():
        token = token.strip()
        if not token:
            continue
        found = book.filter_value(token)
        if found is not None:
            key, value = found
            parsed.filters.setdefault(key, set()).add(value)
        else:
            parsed.keywords.append(token)
    return parsed


def matches_filters(recipe: Recipe, filters: Dict[str, Set[str]]) -> bool:
    """不同筛选器之间是「与」，同一个筛选器的多个值之间是「或」。"""
    if not filters:
        return True
    kitchen_name = recipe.kitchen.name if recipe.kitchen and recipe.kitchen.specified else None
    checks = {
        "type": lambda values: recipe.type in values,
        "kitchen": lambda values: kitchen_name in values,
        "buff": lambda values: recipe.buff is not None and recipe.buff.name in values,
        "foodTag": lambda values: any(tag in values for tag in recipe.food_tags),
        "quality": lambda values: recipe.quality in values,
        "cuisine": lambda values: recipe.cuisine in values,
    }
    for key, values in filters.items():
        if not values:
            continue
        check = checks.get(key)
        if check is not None and not check(values):
            return False
    return True


def _match_reason(book: RecipeBook, recipe: Recipe, keyword: str) -> Optional[str]:
    folded = keyword.casefold()
    alias = book.aliases.get(keyword, keyword)
    if alias and alias in recipe.ingredient_tokens:
        return "ingredient"
    if folded and folded in recipe.search_name.casefold():
        return "name"
    if keyword.isdigit() and int(keyword) == recipe.number:
        return "number"
    return None


def search(
    book: RecipeBook,
    query: str,
    *,
    limit: Optional[int] = None,
) -> Tuple[List[RecipeHit], ParsedQuery]:
    """按关键词 + 筛选条件搜索，返回命中的菜谱（按编号排序）。"""
    parsed = parse_query(book, query)
    if parsed.is_empty:
        return [], parsed

    pool = [recipe for recipe in book.recipes if matches_filters(recipe, parsed.filters)]
    hits: List[RecipeHit] = []
    for recipe in pool:
        reasons: List[str] = []
        matched = True
        for keyword in parsed.keywords:
            reason = _match_reason(book, recipe, keyword)
            if reason is None:
                matched = False
                break
            reasons.append(reason)
        if not matched:
            continue
        hits.append(RecipeHit(recipe=recipe, reasons=reasons or ["filter"]))

    hits.sort(key=lambda hit: hit.recipe.number)
    if limit is not None and limit > 0:
        return hits[:limit], parsed
    return hits, parsed


def list_by_filter(book: RecipeBook, key: str, value: str) -> List[Recipe]:
    return [recipe for recipe in book.recipes if matches_filters(recipe, {key: {value}})]


def split_sections(
    hits: Sequence[RecipeHit], query: str
) -> Tuple[List[RecipeHit], List[RecipeHit]]:
    """单个关键词时按站点习惯分成「可用它烹饪」和「名字里有它」两组。"""
    by_ingredient = [hit for hit in hits if "ingredient" in hit.reasons]
    rest = [hit for hit in hits if hit not in by_ingredient]
    return by_ingredient, rest


def filter_summary(filters: Dict[str, Set[str]]) -> str:
    parts = []
    for key, values in filters.items():
        label = FILTER_LABELS.get(key, key)
        parts.append(f"{label}：{'/'.join(sorted(values))}")
    return " · ".join(parts)
