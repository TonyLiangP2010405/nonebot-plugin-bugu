"""运行时单例：HTTP 客户端、字体、收集进度。

插件里所有命令都从这里拿，避免每次请求都新建连接池。
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from nonebot import get_plugin_config

from .api import BuguClient, ImageCache
from .collection import CollectionStore
from .config import Config
from .fonts import FontSet, resolve_fonts

_client: Optional[BuguClient] = None
_fonts: Optional[FontSet] = None
_fonts_key: Optional[tuple] = None
_store: Optional[CollectionStore] = None


def get_config() -> Config:
    return get_plugin_config(Config)


def _localstore_dir(kind: str) -> Optional[Path]:
    try:
        from nonebot_plugin_localstore import get_plugin_cache_dir, get_plugin_data_dir

        base = get_plugin_data_dir() if kind == "data" else get_plugin_cache_dir()
        return base
    except Exception:  # localstore 没装 / 不在插件上下文中
        return None


def default_cache_dir() -> Path:
    base = _localstore_dir("cache")
    if base is not None:
        return base / "images"
    return Path(tempfile.gettempdir()) / "nonebot-plugin-bugu" / "images"


def default_data_dir() -> Path:
    base = _localstore_dir("data")
    if base is not None:
        return base
    return Path(tempfile.gettempdir()) / "nonebot-plugin-bugu" / "data"


def get_client(config: Optional[Config] = None) -> BuguClient:
    global _client
    if _client is None:
        cfg = config or get_config()
        _client = BuguClient(
            api_base=cfg.bugu_api_base,
            timeout=cfg.bugu_request_timeout,
            data_ttl=cfg.bugu_data_cache_ttl,
            image_cache=ImageCache(default_cache_dir(), cfg.bugu_image_cache_ttl),
        )
    return _client


def set_client(client: Optional[BuguClient]) -> None:
    """测试 / 热切换用。"""
    global _client
    _client = client


def get_fonts(config: Optional[Config] = None) -> FontSet:
    global _fonts, _fonts_key
    cfg = config or get_config()
    key = (
        cfg.bugu_font_path,
        cfg.bugu_font_index,
        cfg.bugu_bold_font_path,
        cfg.bugu_bold_font_index,
    )
    if _fonts is None or _fonts_key != key:
        _fonts = resolve_fonts(
            regular_path=cfg.bugu_font_path,
            regular_index=cfg.bugu_font_index,
            bold_path=cfg.bugu_bold_font_path,
            bold_index=cfg.bugu_bold_font_index,
        )
        _fonts_key = key
    return _fonts


def reset_fonts() -> None:
    global _fonts, _fonts_key
    _fonts = None
    _fonts_key = None


def get_store(config: Optional[Config] = None) -> CollectionStore:
    global _store
    if _store is None:
        cfg = config or get_config()
        path = Path(cfg.bugu_collection_path) if cfg.bugu_collection_path else default_data_dir() / "collection.json"
        _store = CollectionStore(path)
    return _store


def set_store(store: Optional[CollectionStore]) -> None:
    global _store
    _store = store
