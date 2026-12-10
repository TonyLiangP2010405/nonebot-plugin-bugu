"""按物品原名检索可随包读取的游戏图片。"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Iterable
from unicodedata import normalize

from ..api import BUNDLED_IMAGE_DIR, CATALOG_DIR, ImageCache

OBJECT_KINDS = ("家具", "作物", "食材", "花卉", "物种", "菜谱")
ALL_KINDS = (*OBJECT_KINDS, "友邻")


@lru_cache(maxsize=1)
def _artwork_index() -> dict[tuple[str, str], set[str]]:
    bundled = ImageCache(BUNDLED_IMAGE_DIR, ttl=0)
    index: dict[tuple[str, str], set[str]] = {}
    exists: dict[str, bool] = {}

    def add(kind: str, name: str, url: str) -> None:
        if not name or not url:
            return
        if url not in exists:
            exists[url] = bundled.path_for(url).is_file()
        if exists[url]:
            index.setdefault((kind, _name(name)), set()).add(url)

    for file, key, kind, field in (
        ("recipes", "recipes", "菜谱", "dish"),
        ("furniture", "furniture", "家具", "iconUrl"),
        ("flowers", "flowers", "花卉", "icon"),
        ("starsea", "species", "物种", "icon"),
        ("neighbors", "neighbors", "友邻", "avatar"),
    ):
        try:
            payload = json.loads((CATALOG_DIR / f"offline_{file}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for row in payload.get(key, []):
            url = row.get(field) or (row.get("portrait") if kind == "友邻" else "")
            add(kind, row["name"], url)
            if kind == "物种":
                add(kind, row.get("displayName", ""), url)
            if kind == "菜谱":
                for ingredient in row.get("ingredients", []):
                    for name, icon in zip(ingredient.get("names", []), ingredient.get("icons", [])):
                        if icon:
                            add("作物" if "/img/plant/" in icon else "食材", name, icon)
    return index


def _name(value: str) -> str:
    return normalize("NFKC", value).strip().casefold()


def find_artwork(name: str, kinds: tuple[str, ...] = ALL_KINDS) -> str:
    """只接受可唯一确认的同名条目，避免把相似物品的图配错。"""
    index = _artwork_index()
    key = _name(name)
    matches = set().union(*(index.get((kind, key), set()) for kind in kinds))
    return next(iter(matches)) if len(matches) == 1 else ""


def load_bundled_artwork(urls: Iterable[str]) -> dict[str, bytes]:
    """统一从随包图片读取，不因跨模块配图访问第三方站点。"""
    bundled = ImageCache(BUNDLED_IMAGE_DIR, ttl=0)
    images = {}
    for url in dict.fromkeys(filter(None, urls)):
        data = bundled.read(url)
        if data is not None:
            images[url] = data
    return images
