"""字段兜底与通用小工具。

接口里 null / 缺字段 / 类型不对的情况不少，统一在这里收敛，
各个 ``data.py`` 抓到什么就用什么，不会因为上游改字段把插件打挂。
"""

from __future__ import annotations

from typing import Any, List, Optional

GRADE_TEXT = {"S": "金色", "A": "紫色", "B": "蓝色", "C": "普通"}
GRADE_RANK = {"S": 0, "A": 1, "B": 2, "C": 3}


def grade_text(grade: str) -> str:
    return GRADE_TEXT.get((grade or "").upper(), "未知")


def grade_rank(grade: str) -> int:
    return GRADE_RANK.get((grade or "").upper(), 4)


def absolute_url(base: str, url: Optional[str]) -> str:
    if not url:
        return ""
    if url.startswith(("http://", "https://")):
        return url
    base = base.rstrip("/")
    return base + url if url.startswith("/") else f"{base}/{url}"


def clean_text(value: Any, default: str = "") -> str:
    """统一换行符、去掉首尾空白。"""
    if value is None:
        return default
    text = value if isinstance(value, str) else str(value)
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def as_str(value: Any, default: str = "") -> str:
    return default if value is None else str(value)


def as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def as_optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def as_str_list(value: Any) -> List[str]:
    if not isinstance(value, (list, tuple)):
        return []
    out: List[str] = []
    for item in value:
        text = as_str(item)
        if text:
            out.append(text)
    return out


def as_int_list(value: Any) -> List[int]:
    if not isinstance(value, (list, tuple)):
        return []
    out: List[int] = []
    for item in value:
        try:
            out.append(int(item))
        except (TypeError, ValueError):
            continue
    return out
