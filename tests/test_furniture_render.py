import io
from dataclasses import replace

import pytest
from PIL import Image

from nonebot_plugin_bugu.features.furniture.render import (
    render_furniture_card,
    render_furniture_catalog,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _fonts():
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")


def _artwork() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGBA", (120, 90), (190, 65, 45, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_detail_uses_actual_artwork_and_handles_long_names(furniture_book) -> None:
    item = replace(furniture_book.by_id(780), name="花叶拼布沙发" * 6)
    with_art = render_furniture_card(
        furniture_book, item, {item.icon: _artwork()}, fonts=_fonts()
    )
    without_art = render_furniture_card(furniture_book, item, {}, fonts=_fonts())

    assert with_art.startswith(PNG_MAGIC)
    assert with_art != without_art
    with Image.open(io.BytesIO(with_art)) as image:
        assert image.width == 1000
        assert image.height > 400


def test_detail_renders_all_blank_optional_fields(furniture_book) -> None:
    item = furniture_book.by_id(33)

    png = render_furniture_card(furniture_book, item, {}, fonts=_fonts())

    assert png.startswith(PNG_MAGIC)
    with Image.open(io.BytesIO(png)) as image:
        assert image.height > 400


def test_catalog_renders_five_columns_and_missing_images(furniture_book) -> None:
    items = furniture_book.furniture
    images = {items[0].icon: _artwork()}

    png = render_furniture_catalog(
        furniture_book,
        items,
        images,
        page=1,
        total_pages=1,
        total_items=3,
        fonts=_fonts(),
    )

    assert png.startswith(PNG_MAGIC)
    with Image.open(io.BytesIO(png)) as image:
        assert image.width == 1200
        assert image.height > 400
