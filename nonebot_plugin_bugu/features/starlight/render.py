"""从星光小站的文字回复提取卡片内容和复制文本。"""

from __future__ import annotations

import re

from ...config import STARLIGHT_ORIGIN
from ..artwork import OBJECT_KINDS, find_artwork
from ..cards import CardContent, CardSection

SOURCE = "数据来源：星光小站"
ARTWORK_KINDS = {
    "vegetable_price": ("作物",),
    "gelian_shop": OBJECT_KINDS,
    "consignment": OBJECT_KINDS,
    "wanted": OBJECT_KINDS,
    "featured-flowers": ("花卉", "物种"),
    "ranking": ("物种",),
    "habitats": ("家具",),
}

URL = re.compile(r"https?://[^\s<>，。！？；）】]+")
VALUE = re.compile(
    r"(?:记录编号|编号|星空码|蓝图码|邀请码|验证码|游戏 UID|米游社 UID|UID|QQ 群)"
    r" +[A-Za-z0-9_-]+(?:、[A-Za-z0-9_-]+)*"
)
PAGE = re.compile(r"第 \d+(?: / \d+)? 页")
PREVIEW_LABELS = ("3D 效果", "图片", "分享原图", "2D 俯视")


def card_content(
    reply: str,
    title: str,
    *,
    detail: bool = False,
    copy_commands: bool = False,
    artwork_kinds: tuple[str, ...] = (),
) -> CardContent:
    """保留原回复的分段，将链接和明确标注的值附在卡片下方。"""
    sections = []
    extras = []
    links = {}
    previews = {}
    page_label = ""
    subtitle = ""
    numbered = False
    record_number = 0
    blocks = reply.strip().split("\n\n")
    for index, block in enumerate(blocks):
        lines = block.splitlines()
        if not lines:
            continue
        # 排行单物种查询在分页标题之前带一行物种和排序方式。
        if index == 0 and len(lines) > 1 and lines[1].startswith("星光小站 · "):
            subtitle = lines.pop(0)
        if index == 0 and lines[0].startswith(("星光小站 · ", "星谷问答助手 · ")):
            heading = lines.pop(0)
            if heading.startswith("星谷问答助手"):
                title, _, subtitle = heading.partition(" · ")
            else:
                heading = heading.removeprefix("星光小站 · ")
                page_match = PAGE.search(heading)
                if page_match:
                    page_label = page_match.group()
                    heading = heading[: page_match.start()].rstrip(" ·")
                    numbered = True
                title = heading or title
        display_lines = []
        copies = []
        thumbnail_url = ""
        number = 0
        if (
            numbered
            and index > 0
            and lines
            and not (len(lines) == 1 and URL.fullmatch(lines[0]))
            and not lines[0].startswith("小栖地 · ")
        ):
            record_number += 1
            number = record_number
        for line in lines:
            match = URL.search(line)
            if match and line[match.end() :].strip() == "":
                label = line[: match.start()].strip()
                if label == "配图" and match.group().startswith(f"{STARLIGHT_ORIGIN}/uploads/"):
                    thumbnail_url = match.group()
                    continue
                if not label or label in (*PREVIEW_LABELS, "原帖", "3D 侧视", "活动链接"):
                    url = match.group()
                    links.setdefault(
                        url, " · ".join(filter(None, [str(number) if number else "", label]))
                    )
                    if (
                        detail
                        and label in PREVIEW_LABELS
                        and url.startswith(f"{STARLIGHT_ORIGIN}/uploads/")
                    ):
                        previews[label] = url
                    continue
            for value in VALUE.findall(line):
                if value not in copies:
                    copies.append(value)
            for url in URL.findall(line):
                links.setdefault(url, str(number) if number else "")
            if copy_commands and line.strip():
                copies.append(line.strip())
            display_lines.append(line)
        if not display_lines:
            continue
        heading = ""
        if number or (len(blocks) > 1 and len(display_lines) > 1):
            heading = display_lines.pop(0)
            # 频道记录的名称单独醒目展示，价格和发布者等跟在下一行。
            if number and " · " in heading:
                heading, _, fields = heading.partition(" · ")
                display_lines.insert(0, fields)
        icon = find_artwork(heading, artwork_kinds) if heading and artwork_kinds else ""
        sections.append(CardSection(heading, tuple(display_lines), number, icon, thumbnail_url))
        if copies:
            joined = " · ".join(copies) if not copy_commands else "\n".join(dict.fromkeys(copies))
            extras.append(f"{number}. {joined}" if number else joined)
    if not sections:
        sections.append(CardSection("", ("链接见图片下方。" if links else "暂无内容。",)))
    extras.extend(f"{label} {url}" if label else url for url, label in links.items())
    preview_url = next((previews[label] for label in PREVIEW_LABELS if label in previews), "")
    return CardContent(title, subtitle, page_label, tuple(sections), "\n".join(extras), preview_url)
