import io

import pytest

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _fonts():
    from nonebot_plugin_bugu_starsea.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:  # 机器上没有中文字体时跳过渲染测试
        pytest.skip(f"没有可用的中文字体：{exc}")


def _png(size: tuple[int, int], color=(30, 60, 120, 255)) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGBA", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def test_ordered_points(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import ordered_points

    points = ordered_points(starsea_data.maps[0])
    assert len(points) == 3
    # 从上到下、从左到右
    assert [pt.name for pt in points] == ["由此前往塔法T31区", "迷途小屋之屿", "禾夏H83区"]


def test_grade_color() -> None:
    from nonebot_plugin_bugu_starsea.render import GRADE_UNKNOWN, grade_color

    assert grade_color("S") != grade_color("C")
    assert grade_color("") == GRADE_UNKNOWN


def test_render_map_card(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import render_map_card

    png = render_map_card(
        starsea_data,
        starsea_data.maps[0],
        _png((600, 338)),
        fonts=_fonts(),
    )
    assert png.startswith(PNG_MAGIC)
    assert len(png) > 10_000

    from PIL import Image

    with Image.open(io.BytesIO(png)) as img:
        assert img.width == 1200
        assert img.height > 500


def test_render_map_card_width(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import render_map_card

    png = render_map_card(
        starsea_data, starsea_data.maps[0], _png((600, 338)), fonts=_fonts(), width=900
    )
    from PIL import Image

    with Image.open(io.BytesIO(png)) as img:
        assert img.width == 900


def test_render_map_card_missing_image(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import RenderError, render_map_card

    with pytest.raises(RenderError):
        render_map_card(starsea_data, starsea_data.maps[0], None, fonts=_fonts())


def test_render_point_card(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import render_point_card

    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    icons = {sp.id: _png((116, 113)) for sp in starsea_data.species_of(point)}
    png = render_point_card(
        starsea_data,
        sea_map,
        point,
        _png((396, 166)),
        icons,
        fonts=_fonts(),
    )
    assert png.startswith(PNG_MAGIC)

    from PIL import Image

    with Image.open(io.BytesIO(png)) as img:
        assert img.width == 1040
        assert img.height > 600


def test_render_point_card_without_assets(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import render_point_card

    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    # 头图和图标全都没下到，也要能出一张（图标位置画等级字母）
    png = render_point_card(starsea_data, sea_map, point, None, {}, fonts=_fonts())
    assert png.startswith(PNG_MAGIC)


def test_render_special_point(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import render_point_card

    sea_map = starsea_data.maps[0]
    station = next(p for p in sea_map.points if p.name == "禾夏H83区")
    png = render_point_card(starsea_data, sea_map, station, None, {}, fonts=_fonts())
    assert png.startswith(PNG_MAGIC)


def test_render_bad_image(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.render import RenderError, render_map_card

    with pytest.raises(RenderError):
        render_map_card(starsea_data, starsea_data.maps[0], b"not an image", fonts=_fonts())


def test_fit_text_and_wrap() -> None:
    from PIL import Image, ImageDraw

    from nonebot_plugin_bugu_starsea.render import fit_text, wrap_text

    fonts = _fonts()
    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = fonts.get(16)

    assert fit_text(draw, "短名字", font, 500) == "短名字"
    cut = fit_text(draw, "很长的名字" * 5, font, 80)
    assert cut.endswith("…")
    assert draw.textlength(cut, font=font) <= 80 + 1

    lines = wrap_text(draw, "创想卡：向日葵双耳陶罐", font, 120, max_lines=2)
    assert 1 <= len(lines) <= 2
    assert "".join(lines).startswith("创想卡")
