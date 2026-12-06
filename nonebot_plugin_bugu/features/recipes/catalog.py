"""将公测 1.0 核对过的菜谱合并进布谷接口响应。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

CATALOG_PATH = Path(__file__).parents[2] / "catalog" / "recipes_1_0.json"
AUDITED_VERSION = "beta:157:347531671494"
EDITION_ANCHORS = {1: "炒鲜蔬", 39: "时鱼汤", 76: "和煦花果茶", 143: "乡蔬小麦面"}


@lru_cache(maxsize=1)
def _catalog() -> Dict[int, dict]:
    return {row["number"]: row for row in json.loads(CATALOG_PATH.read_text(encoding="utf-8"))}


def complete_recipes(payload: Dict[str, Any], rows: List[dict]) -> Tuple[List[dict], bool]:
    """按公测编号补占位菜谱，已审计版本另有逐字段修正。"""
    if payload.get("set") != "beta":
        return rows, False
    names = {row.get("number"): row.get("name") for row in rows}
    if not all(names.get(number) == name for number, name in EDITION_ANCHORS.items()):
        return rows, False

    audited = payload.get("version") == AUDITED_VERSION
    catalog = _catalog()
    result = []
    changed = False
    for row in rows:
        extra = catalog.get(row.get("number"))
        if extra is None:
            result.append(row)
            continue
        unnamed = not row.get("name") or not row.get("nameSpecified", True)
        if unnamed or (audited and row.get("name") == extra["name"]):
            result.append(_complete(row, extra, unnamed))
            changed = True
        else:
            result.append(row)
    return result, changed


def _complete(row: dict, extra: dict, unnamed: bool) -> dict:
    merged = {**row, **extra, "nameSpecified": True}
    merged["foodTags"] = list(dict.fromkeys([*(row.get("foodTags") or []), *extra.get("foodTags", [])]))
    if unnamed:
        merged["descriptionText"] = row.get("description") or ""
        merged["incompleteNotice"] = extra.get("incompleteNotice", "部分资料待公测实测补充。")
        merged["incomplete"] = False
        if extra.get("isMiracle"):
            merged.update(kitchen=None, ingredients=[])

    search = row.get("search") or {}
    tokens = search.get("ingredientTokens") or []
    if "ingredients" in extra:
        tokens = [name for slot in extra["ingredients"] for name in slot["names"]]
        old_icons = {
            (slot.get("label"), slot.get("quality")): slot.get("icons")
            for slot in row.get("ingredients") or []
            if isinstance(slot, dict)
        }
        merged["ingredients"] = [
            {**slot, "icons": old_icons.get((slot["label"], slot.get("quality")))}
            for slot in extra["ingredients"]
        ]
    merged["search"] = {
        **search,
        "name": " ".join([extra["name"], *extra.get("aliases", [])]),
        "ingredientTokens": tokens,
    }
    return merged
