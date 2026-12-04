"""运行时单例：HTTP 客户端 + 字体 + 缓存目录。

插件里所有命令都从这里拿客户端，避免每次请求都新建连接池。
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from nonebot import get_plugin_config

from .api import ImageCache, StarSeaClient
from .config import Config
from .fonts import FontSet, resolve_fonts

_client: Optional[StarSeaClient] = None
_fonts: Optional[FontSet] = None
_fonts_key: Optional[tuple] = None


def get_config() -> Config:
    return get_plugin_config(Config)


def default_cache_dir() -> Path:
    """图片缓存目录：优先用 localstore 给的插件缓存目录。"""
    try:
        from nonebot_plugin_localstore import get_plugin_cache_dir

        return get_plugin_cache_dir() / "images"
    except Exception:  # localstore 没装 / 不在插件上下文中
        return Path(tempfile.gettempdir()) / "nonebot-plugin-bugu-starsea" / "images"


def get_client(config: Optional[Config] = None) -> StarSeaClient:
    """取（必要时创建）全局客户端。"""
    global _client
    if _client is None:
        cfg = config or get_config()
        _client = StarSeaClient(
            api_base=cfg.bugu_api_base,
            timeout=cfg.bugu_request_timeout,
            data_ttl=cfg.bugu_data_cache_ttl,
            image_cache=ImageCache(default_cache_dir(), cfg.bugu_image_cache_ttl),
        )
    return _client


def set_client(client: Optional[StarSeaClient]) -> None:
    """测试 / 热切换用。"""
    global _client
    _client = client


def get_fonts(config: Optional[Config] = None) -> FontSet:
    """取（必要时探测）字体，配置变了会重新探测。"""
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
