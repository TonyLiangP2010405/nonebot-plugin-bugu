import io

import httpx
import pytest
from PIL import Image

from nonebot_plugin_bugu.api import BuguClient
from nonebot_plugin_bugu.config import DEFAULT_API_BASE, Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.starsea.reply import reply_map
from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def unavailable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("network disabled", request=request)


def offline_client() -> BuguClient:
    client = BuguClient(
        api_base=DEFAULT_API_BASE,
        transport=httpx.MockTransport(unavailable),
    )
    return client


async def test_recipe_snapshot_is_the_current_named_catalog() -> None:
    client = offline_client()
    try:
        book = await client.get_recipes()
        assert book.count == 157
        assert all(recipe.name and recipe.specified for recipe in book.recipes)
        assert book.find_exact("新春饺子") is not None
        assert book.find_exact("橙香桃包") is None
        assert book.by_number(103).name == "乡蔬小麦面"
    finally:
        await client.aclose()


async def test_neighbor_snapshot_excludes_connection_test_profiles() -> None:
    client = offline_client()
    try:
        book = await client.get_neighbors()
        assert len(book.neighbors) == 10
        assert book.find("云果").profile.birthday == "9月19日"
        assert book.find("幻雪") is None
        assert book.find("纳蕾娜") is None
    finally:
        await client.aclose()


async def test_flower_snapshot_includes_verified_petunia_details() -> None:
    client = offline_client()
    try:
        book = await client.get_flowers()
        assert len(book.flowers) == 93
        assert len(book.species) == 14
        assert book.find_flower("浅蓝矮牵牛").grade == "A"
        assert book.find_flower("浅蓝矮牵牛").icon
    finally:
        await client.aclose()


async def test_starsea_snapshot_uses_current_official_point_names() -> None:
    client = offline_client()
    try:
        data = await client.get_starsea()
        assert data.point_count == 43
        assert len(data.species) == 180
        points = data.find_map("H83").points
        assert "转角湖心露屿" in {point.name for point in points}
        assert "湖心屿" not in {point.name for point in points}
    finally:
        await client.aclose()


async def test_default_refresh_reloads_snapshots_without_network() -> None:
    client = offline_client()
    try:
        data = await client.preload_all(force=True)
        assert data["recipes"].count == 157
        assert len(data["neighbors"].neighbors) == 10
        assert data["furniture"].count == 953
    finally:
        await client.aclose()


async def test_key_artwork_is_available_without_network() -> None:
    client = offline_client()
    try:
        data = await client.preload_all()
        urls = [
            data["recipes"].find_exact("炒鲜蔬").dish,
            data["neighbors"].find("云果").portrait,
            data["flowers"].find_flower("黄百合").icon,
            data["furniture"].find_exact("花叶拼布沙发").icon,
            data["starsea"].maps[0].image,
        ]
        for url in urls:
            raw = await client.get_image(url)
            assert raw, url
            image = Image.open(io.BytesIO(raw))
            image.load()
            assert image.width > 0 and image.height > 0
    finally:
        await client.aclose()


async def test_offline_map_command_returns_an_image() -> None:
    client = offline_client()
    try:
        fonts = resolve_fonts()
    except FontError as exc:
        await client.aclose()
        pytest.skip(f"没有可用的中文字体：{exc}")
    try:
        reply = await reply_map("H83", ReplyEnv(client, Config(), fonts))
        assert isinstance(reply, bytes)
        assert reply.startswith(PNG_MAGIC)
    finally:
        await client.aclose()


async def test_recipe_search_keeps_common_ingredient_aliases() -> None:
    from nonebot_plugin_bugu.features.recipes.search import search

    client = offline_client()
    try:
        book = await client.get_recipes()
        expected = {"蔬菜": 28, "水果": 30, "谷物": 21, "萝卜": 5, "河鱼": 5}
        for query, count in expected.items():
            hits, _ = search(book, query)
            assert sum("ingredient" in hit.reasons for hit in hits) == count, query
    finally:
        await client.aclose()


def test_legacy_api_base_migrates_to_bundled_mode() -> None:
    config = Config(bugu_api_base="https://bugu.nsun200512.cc/")
    assert config.bugu_api_base == DEFAULT_API_BASE


async def test_point_without_header_does_not_reserve_blank_banner() -> None:
    from nonebot_plugin_bugu.features.starsea.render import render_point_card

    client = offline_client()
    try:
        data = await client.get_starsea()
        fonts = resolve_fonts()
        sea_map = data.maps[0]
        point = next(point for point in sea_map.points if point.species_ids)
        icons = {species.id: None for species in data.species_of(point)}
        without_header = Image.open(io.BytesIO(render_point_card(
            data, sea_map, point, None, icons, fonts=fonts,
        )))
        buffer = io.BytesIO()
        Image.new("RGBA", (968, 200), (30, 50, 80, 255)).save(buffer, format="PNG")
        with_header = Image.open(io.BytesIO(render_point_card(
            data, sea_map, point, buffer.getvalue(), icons, fonts=fonts,
        )))
        assert with_header.height - without_header.height >= 150
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")
    finally:
        await client.aclose()
