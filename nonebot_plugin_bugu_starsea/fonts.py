"""中文字体查找。

图片卡片里的字全靠这个模块：优先用配置里指定的字体，
没配就在常见系统字体里挑一个能显示中文的（macOS / Linux / Windows 都覆盖）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:  # 没装 Pillow 时插件仍要能导入，具体报错留给渲染阶段
    from PIL import ImageFont
except ImportError:  # pragma: no cover - 依赖已写在 pyproject 里
    ImageFont = None  # type: ignore[assignment]


class FontError(RuntimeError):
    """找不到可用的中文字体。"""


@dataclass(frozen=True)
class FontChoice:
    """一个字体文件 + ttc 里的索引。"""

    path: str
    index: int = 0

    @property
    def exists(self) -> bool:
        return Path(self.path).is_file()


# (常规体, 粗体)；粗体为 None 时用常规体加描边模拟
_CANDIDATES: List[Tuple[FontChoice, Optional[FontChoice]]] = [
    # ---- macOS
    (
        FontChoice("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
        FontChoice("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
    ),
    (
        FontChoice("/System/Library/Fonts/PingFang.ttc", 0),
        FontChoice("/System/Library/Fonts/PingFang.ttc", 1),
    ),
    (
        FontChoice("/System/Library/Fonts/STHeiti Light.ttc", 1),
        FontChoice("/System/Library/Fonts/STHeiti Medium.ttc", 1),
    ),
    (
        FontChoice("/System/Library/Fonts/Supplemental/Songti.ttc", 3),
        FontChoice("/System/Library/Fonts/Supplemental/Songti.ttc", 1),
    ),
    (FontChoice("/Library/Fonts/Arial Unicode.ttf", 0), None),
    # ---- Linux（Noto / 文泉驿 / 文鼎）
    (
        FontChoice("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
        FontChoice("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ),
    (
        FontChoice("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", 0),
        FontChoice("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc", 0),
    ),
    (
        FontChoice("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
        FontChoice("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", 0),
    ),
    (
        FontChoice("/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf", 0),
        FontChoice("/usr/share/fonts/opentype/noto/NotoSansCJKsc-Bold.otf", 0),
    ),
    (FontChoice("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0), None),
    (FontChoice("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0), None),
    (FontChoice("/usr/share/fonts/truetype/arphic/uming.ttc", 0), None),
    # ---- Windows
    (
        FontChoice("C:/Windows/Fonts/msyh.ttc", 0),
        FontChoice("C:/Windows/Fonts/msyhbd.ttc", 0),
    ),
    (FontChoice("C:/Windows/Fonts/simhei.ttf", 0), None),
    (FontChoice("C:/Windows/Fonts/simsun.ttc", 0), None),
]


class FontSet:
    """按字号取字体；粗体优先用真粗体，没有就描边模拟。"""

    def __init__(
        self,
        regular: FontChoice,
        bold: Optional[FontChoice] = None,
        *,
        faux_bold: bool = False,
    ) -> None:
        self.regular = regular
        self.bold = bold or regular
        self.faux_bold = faux_bold or bold is None
        self._cache: Dict[Tuple[int, bool], object] = {}

    def get(self, size: int, bold: bool = False):
        if ImageFont is None:  # pragma: no cover
            raise FontError("未安装 Pillow，无法渲染图片")
        key = (int(size), bool(bold))
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        choice = self.bold if bold else self.regular
        try:
            font = ImageFont.truetype(choice.path, int(size), index=choice.index)
        except OSError as exc:  # 字体文件损坏 / 索引越界
            raise FontError(f"加载字体失败：{choice.path}（{exc}）") from exc
        self._cache[key] = font
        return font

    def stroke(self, bold: bool) -> int:
        """粗体是模拟的才需要描边（真粗体返回 0）。"""
        return 1 if (bold and self.faux_bold) else 0


def resolve_fonts(
    *,
    regular_path: str = "",
    regular_index: int = 0,
    bold_path: str = "",
    bold_index: int = 0,
) -> FontSet:
    """确定用哪套字体；用户配置优先，否则自动探测。"""
    if regular_path:
        regular = FontChoice(regular_path, regular_index)
        if not regular.exists:
            raise FontError(f"配置的字体文件不存在：{regular_path}")
        bold = FontChoice(bold_path, bold_index) if bold_path else None
        if bold is not None and not bold.exists:
            raise FontError(f"配置的粗体字体文件不存在：{bold_path}")
        return FontSet(regular, bold, faux_bold=bold is None)

    for regular, bold in _CANDIDATES:
        if not regular.exists:
            continue
        if bold is not None and not bold.exists:
            bold = None
        return FontSet(regular, bold, faux_bold=bold is None)

    raise FontError(
        "没找到可用的中文字体，请在 .env 里设置 BUGU_FONT_PATH 指向一个中文字体文件"
    )


def describe_fonts(fonts: FontSet) -> str:
    """调试用：把当前字体说出来。"""
    bold = fonts.bold.path if fonts.bold else "(模拟)"
    return f"regular={fonts.regular.path}#{fonts.regular.index} bold={bold}"
