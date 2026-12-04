import io

import pytest

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _fonts():
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:  # 机器上没有中文字体时跳过渲染测试
        pytest.skip(f"没有可用的中文字体：{exc}")


def _png(size: tuple, color=(30, 60, 120, 255)) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGBA", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _size(png: bytes) -> tuple:
    from PIL import Image

    with Image.open(io.BytesIO(png)) as img:
        return img.size


def test_ordered_points(starsea_data) -> None:
    from nonebot_plugin_bugu.features.starsea.render import ordered_points

    points = ordered_points(starsea_data.maps[0])
    assert [pt.name for pt in points] == ["由此前往塔法T31区", "迷途小屋之屿", "禾夏H83区"]


def test_grade_color() -> None:
    from nonebot_plugin_bugu.draw import GRADE_UNKNOWN, grade_color

    assert grade_color("S") != grade_color("C")
    assert grade_color("") == GRADE_UNKNOWN


def test_render_map_card(starsea_data) -> None:
    from nonebot_plugin_bugu.features.starsea.render import render_map_card

    png = render_map_card(starsea_data, starsea_data.maps[0], _png((600, 338)), fonts=_fonts())
    assert png.startswith(PNG_MAGIC)
    assert _size(png)[0] == 1200


def test_render_map_card_with_collection(starsea_data) -> None:
    from nonebot_plugin_bugu.features.starsea.render import render_map_card

    point = next(p for p in starsea_data.maps[0].points if p.species_ids)
    collected = {point.species_ids[0]}
    png = render_map_card(
        starsea_data, starsea_data.maps[0], _png((600, 338)), fonts=_fonts(), collected=collected
    )
    assert png.startswith(PNG_MAGIC)


def test_render_map_card_missing_image(starsea_data) -> None:
    from nonebot_plugin_bugu.draw import DrawError
    from nonebot_plugin_bugu.features.starsea.render import render_map_card

    with pytest.raises(DrawError):
        render_map_card(starsea_data, starsea_data.maps[0], None, fonts=_fonts())


def test_render_point_card(starsea_data) -> None:
    from nonebot_plugin_bugu.features.starsea.render import render_point_card

    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    icons = {sp.id: _png((116, 113)) for sp in starsea_data.species_of(point)}
    png = render_point_card(
        starsea_data, sea_map, point, _png((396, 166)), icons, fonts=_fonts()
    )
    assert png.startswith(PNG_MAGIC)
    assert _size(png)[0] == 1040


def test_render_point_card_with_collection(starsea_data) -> None:
    from nonebot_plugin_bugu.features.starsea.render import render_point_card

    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    species = starsea_data.species_of(point)
    png = render_point_card(
        starsea_data,
        sea_map,
        point,
        None,
        {},
        fonts=_fonts(),
        collected={sp.id for sp in species[:3]},
    )
    assert png.startswith(PNG_MAGIC)


def test_render_point_card_without_assets(starsea_data) -> None:
    from nonebot_plugin_bugu.features.starsea.render import render_point_card

    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    assert render_point_card(starsea_data, sea_map, point, None, {}, fonts=_fonts()).startswith(
        PNG_MAGIC
    )


def test_render_special_point(starsea_data) -> None:
    from nonebot_plugin_bugu.features.starsea.render import render_point_card

    sea_map = starsea_data.maps[0]
    station = next(p for p in sea_map.points if p.name == "禾夏H83区")
    assert render_point_card(starsea_data, sea_map, station, None, {}, fonts=_fonts()).startswith(
        PNG_MAGIC
    )
