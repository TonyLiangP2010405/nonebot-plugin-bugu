"""帮助卡片：按「你想做什么」分组，只给能直接抄的例子。

文字版帮助里全是 ``[可选参数]``，不好读；这张图把命令写成完整的一句，
右边跟一句人话说明，并且分成两栏，免得一屏拉太长。
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .draw import (
    CREAM,
    DIM,
    FAINT,
    LINE,
    SOURCE_TEXT,
    YELLOW,
    Draw,
    bold_text,
    finish,
    require_pillow,
    resolve_fontset,
    text_width,
    wrap_text,
)
from .fonts import FontSet

# (命令, 一句人话)；命令里不带前缀，渲染时统一加
HelpItem = Tuple[str, str]

SECTIONS: List[Dict] = [
    {
        "title": "菜谱",
        "note": "157 道",
        "items": [
            ("菜谱 列表", "翻目录，一页 15 道"),
            ("菜谱 列表 2", "看第 2 页，最后那个数字就是页码"),
            ("菜谱 列表 简单", "只看简单类型（也能写 煮锅 / 甜点）"),
            ("菜谱 炒鲜蔬", "查具体一道菜"),
            ("菜谱 47", "按编号查"),
            ("菜谱查 苹果", "拿苹果能做什么菜"),
            ("菜谱 随机", "随便挑一道"),
        ],
    },
    {
        "title": "星海地图",
        "note": "3 张图 · 43 个点位",
        "items": [
            ("星海地图 H83", "看区域地图，点位带编号"),
            ("星海点位 H83", "这个区域有哪些点位"),
            ("星海点位 迷途小屋之屿", "某个点位能采到什么"),
            ("星海 列表", "翻物种图鉴（先列大类）"),
            ("星海 列表 河鱼", "看某一类里的所有物种"),
            ("星海查 三色锦鲤", "这条鱼在哪些岛上"),
        ],
    },
    {
        "title": "星光小站",
        "items": [
            ("星光", "查看社区频道和操作方法"),
            ("星光 菜价 辣椒", "看各星球的最新收购价"),
            ("星光 商店 矮柜", "查玩家分享的格连商店商品"),
        ],
    },
    {
        "title": "友邻备忘",
        "note": "10 位友邻",
        "items": [
            ("友邻", "友邻名单"),
            ("友邻 云果", "档案卡：立绘、生日、介绍"),
            ("友邻 云果 喜爱", "喜爱清单，也能问好感 / 反感"),
        ],
    },
    {
        "title": "鲜花培育",
        "note": "14 个品种 · 93 种花色",
        "items": [
            ("鲜花", "品种列表"),
            ("鲜花 百合", "培育配方 + 所有花色"),
            ("鲜花 黄百合", "单朵花怎么来、能育出什么"),
        ],
    },
    {
        "title": "家具图鉴",
        "note": "953 件",
        "items": [
            ("家具 列表", "翻家具目录，也能按分类或属性筛选"),
            ("家具 列表 起居 2", "看起居分类的第 2 页"),
            ("家具 花叶拼布沙发", "查具体一件家具"),
            ("家具查 木制 蓝色", "组合筛选材质和品质"),
        ],
    },
    {
        "title": "小贴士",
        "note": "少踩坑",
        "items": [
            ("菜谱 列表 简单 2", "页码写在最后：先条件，后页码"),
            ("星海 列表 鱼", "口语也行：鱼 = 河鱼 + 海鱼"),
            ("布谷", "随时回到这份帮助"),
        ],
    },
]

FOOTER_HINT = "打错字也会提示「是不是在找…」"


def _draw_command(
    draw: Draw, x: float, y: float, prefix: str, command: str, font
) -> int:
    """画一个命令胶囊，返回宽度。"""
    prefix_w = text_width(draw, prefix, font)
    body_w = text_width(draw, command, font)
    width = int(prefix_w + body_w) + 28
    draw.rounded_rectangle([x, y, x + width, y + 34], 17, fill=(34, 46, 84))
    draw.text((x + 14, y + 17), prefix, font=font, fill=YELLOW, anchor="lm")
    draw.text((x + 14 + prefix_w, y + 17), command, font=font, fill=CREAM, anchor="lm")
    return width


def render_help_card(
    prefix: str = "/",
    *,
    fonts: Optional[FontSet] = None,
    width: int = 1280,
    sections: Sequence[Dict] = SECTIONS,
    split_at: int = 3,
    title: str = "布谷工具箱 · 怎么用",
    subtitle: str = "不用记名字：先翻目录，再挑；每条命令都能直接抄。",
    source: str = SOURCE_TEXT,
    hint: str = FOOTER_HINT,
) -> bytes:
    require_pillow()
    font_set = resolve_fontset(fonts)

    from PIL import Image, ImageDraw

    pad = 44
    gap = 40
    col_w = (width - pad * 2 - gap) // 2
    cmd_col_w = 300  # 命令胶囊占的列宽
    desc_w = col_w - cmd_col_w - 24

    # 先量高度：两栏各自累加
    cmd_font = font_set.get(17)
    desc_font = font_set.get(15)
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    heights = [0, 0]
    for index, section in enumerate(sections):
        col = 0 if index < split_at else 1
        heights[col] += 56  # 标题
        for _command, desc in section["items"]:
            lines = wrap_text(probe, desc, desc_font, desc_w, max_lines=2)
            heights[col] += max(46, len(lines) * 22 + 18)
        heights[col] += 18

    header_h = 158
    body_h = max(heights)
    height = header_h + body_h + 70

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # ---- 头部
    title_font = font_set.get(42, True)
    bold_text(draw, (pad, 34), title, title_font, font_set)
    draw.text(
        (pad, 96),
        subtitle,
        font=font_set.get(18),
        fill=DIM,
    )
    draw.line([(pad, header_h - 16), (width - pad, header_h - 16)], fill=LINE, width=1)

    # ---- 两栏
    cursors = [header_h, header_h]
    for index, section in enumerate(sections):
        col = 0 if index < split_at else 1
        x = pad + col * (col_w + gap)
        y = cursors[col]

        # 标题：编号圆点 + 名字 + 数量
        draw.ellipse([x, y + 4, x + 26, y + 30], fill=YELLOW)
        draw.text((x + 13, y + 17), str(index + 1), font=font_set.get(15, True), fill=(42, 33, 24), anchor="mm")
        bold_text(draw, (x + 38, y + 2), section["title"], font_set.get(23, True), font_set)
        note = section.get("note", "")
        if note:
            draw.text(
                (x + 38 + text_width(draw, section["title"], font_set.get(23, True)) + 12, y + 9),
                note,
                font=font_set.get(14),
                fill=FAINT,
            )
        y += 48

        for command, desc in section["items"]:
            chip_y = y + 4
            _draw_command(draw, x, chip_y, prefix, command, cmd_font)
            lines = wrap_text(draw, desc, desc_font, desc_w, max_lines=2)
            desc_y = chip_y + 17 - (len(lines) - 1) * 11
            for i, line in enumerate(lines):
                draw.text((x + cmd_col_w, desc_y + i * 22), line, font=desc_font, fill=DIM, anchor="lm")
            y += max(46, len(lines) * 22 + 18)

        cursors[col] = y + 18

    return finish(
        canvas.crop((0, 0, width, height)),
        width,
        fonts=font_set,
        pad=pad,
        left_text=source,
        right_text=hint,
    )
