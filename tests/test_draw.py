import io

import pytest


def _fonts():
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")


def test_fit_text() -> None:
    from PIL import Image, ImageDraw

    from nonebot_plugin_bugu.draw import fit_text

    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = _fonts().get(16)

    assert fit_text(draw, "短名字", font, 500) == "短名字"
    cut = fit_text(draw, "很长的名字" * 5, font, 80)
    assert cut.endswith("…")
    assert draw.textlength(cut, font=font) <= 81
    assert fit_text(draw, "", font, 100) == ""


def test_wrap_text_single_line() -> None:
    from PIL import Image, ImageDraw

    from nonebot_plugin_bugu.draw import wrap_text

    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = _fonts().get(16)
    assert wrap_text(draw, "短", font, 200) == ["短"]


def test_wrap_text_paragraphs() -> None:
    from PIL import Image, ImageDraw

    from nonebot_plugin_bugu.draw import wrap_text

    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = _fonts().get(16)
    lines = wrap_text(draw, "第一段\n第二段", font, 400, max_lines=5, paragraph_gap=True)
    assert "第一段" in lines
    assert "第二段" in lines
    assert "" in lines  # 段间空行

    tight = wrap_text(draw, "第一段\n第二段", font, 400, max_lines=5)
    assert "第一段" in tight and "第二段" in tight
    assert "" not in tight


def test_wrap_text_max_lines() -> None:
    from PIL import Image, ImageDraw

    from nonebot_plugin_bugu.draw import wrap_text

    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = _fonts().get(16)
    lines = wrap_text(draw, "很长的句子" * 30, font, 100, max_lines=3)
    assert len(lines) <= 3
    assert lines[-1].endswith("…")


def test_chip_and_chip_row() -> None:
    from PIL import Image, ImageDraw

    from nonebot_plugin_bugu.draw import CREAM, YELLOW, chip, chip_row

    image = Image.new("RGBA", (400, 200))
    draw = ImageDraw.Draw(image)
    fonts = _fonts()
    width = chip(draw, 0, 0, "标签", fonts.get(14))
    assert width > 20
    used = chip_row(
        draw,
        0,
        40,
        [("A", YELLOW, CREAM), ("B", YELLOW, CREAM), ("C", YELLOW, CREAM)],
        fonts.get(14),
        120,
    )
    assert used >= 30


def test_background_and_encode() -> None:
    from PIL import Image

    from nonebot_plugin_bugu.draw import background, encode, rounded

    bg = background(100, 80)
    assert bg.size == (100, 80)
    rounded_bg = rounded(bg, 8)
    assert rounded_bg.mode == "RGBA"
    data = encode(bg)
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(data)) as img:
        assert img.size == (100, 80)


def test_number_badge_and_check() -> None:
    from PIL import Image, ImageDraw

    from nonebot_plugin_bugu.draw import check_mark, number_badge

    image = Image.new("RGBA", (200, 200))
    draw = ImageDraw.Draw(image)
    fonts = _fonts()
    number_badge(draw, 50, 50, 1, fonts.get(16, True), special=False)
    number_badge(draw, 50, 100, 12, fonts.get(16, True), special=True)
    check_mark(draw, 150, 50, 12)
    assert image.getbbox() is not None
