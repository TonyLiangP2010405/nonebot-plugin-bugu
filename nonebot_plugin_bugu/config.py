"""插件配置项。

所有字段都可以在 NoneBot 项目的 ``.env`` 里用大写字段名覆盖，例如::

    BUGU_API_BASE=https://bugu.nsun200512.cc
    BUGU_IMAGE_ENABLED=true
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class Config(BaseModel):
    """星海地图插件配置。"""

    bugu_api_base: str = Field(
        default="https://bugu.nsun200512.cc",
        description="布谷工具箱站点地址（数据接口 + 图片都从这里取）",
    )
    bugu_request_timeout: float = Field(
        default=15.0,
        description="单次 HTTP 请求超时时间（秒）",
    )
    bugu_data_cache_ttl: int = Field(
        default=6 * 60 * 60,
        description="星海数据的内存缓存时长（秒），过短会拖慢响应",
    )
    bugu_image_cache_ttl: int = Field(
        default=30 * 24 * 60 * 60,
        description="底图 / 图标 / 头图的磁盘缓存时长（秒）",
    )
    bugu_image_enabled: bool = Field(
        default=True,
        description="是否渲染图片卡片；关闭后只回复文字",
    )
    bugu_cooldown_seconds: int = Field(
        default=3,
        description="同一用户两次出图的最小间隔（秒），0 表示不限制",
    )
    bugu_search_limit: int = Field(
        default=12,
        description="一次搜索最多展示多少个点位",
    )
    bugu_font_path: str = Field(
        default="",
        description="中文字体路径，留空则自动查找系统字体",
    )
    bugu_font_index: int = Field(
        default=0,
        description="字体文件内的索引（.ttc 集合文件用）",
    )
    bugu_bold_font_path: str = Field(
        default="",
        description="粗体中文字体路径，留空则用常规体加描边模拟",
    )
    bugu_bold_font_index: int = Field(
        default=0,
        description="粗体字体文件内的索引（.ttc 集合文件用）",
    )
    bugu_collection_path: str = Field(
        default="",
        description="收集进度文件路径，留空用 nonebot-plugin-localstore 的 data 目录",
    )

    @field_validator("bugu_api_base")
    @classmethod
    def _normalize_base(cls, value: str) -> str:
        value = (value or "").strip().rstrip("/")
        return value or "https://bugu.nsun200512.cc"

    @field_validator("bugu_request_timeout")
    @classmethod
    def _check_timeout(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("bugu_request_timeout 必须大于 0")
        return value

    @field_validator("bugu_data_cache_ttl", "bugu_image_cache_ttl", "bugu_cooldown_seconds")
    @classmethod
    def _check_non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("缓存时长 / 冷却时间不能是负数")
        return value

    @field_validator("bugu_search_limit")
    @classmethod
    def _check_limit(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("bugu_search_limit 必须大于 0")
        return min(value, 50)
