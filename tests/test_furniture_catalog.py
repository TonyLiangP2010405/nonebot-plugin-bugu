import json
from pathlib import Path

import httpx
import pytest

from nonebot_plugin_bugu.api import BUNDLED_IMAGE_DIR, BuguClient, ImageCache
from nonebot_plugin_bugu.config import DEFAULT_API_BASE, Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.furniture.reply import reply_furniture

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def offline_client() -> BuguClient:
    def unavailable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network disabled", request=request)

    return BuguClient(api_base=DEFAULT_API_BASE, transport=httpx.MockTransport(unavailable))


async def test_full_furniture_snapshot_has_every_public_beta_entry() -> None:
    client = offline_client()
    try:
        book = await client.get_furniture()
        ids = {item.id for item in book.furniture}
        names = {item.name for item in book.furniture}
        icons = [item.icon for item in book.furniture]

        assert book.count == 953
        assert len(ids) == 953
        assert len(names) == 953
        assert min(ids) == 1 and max(ids) == 977
        assert len(set(range(1, 978)) - ids) == 24
        assert len(set(icons)) == 953

        assert {
            option.value: option.count for option in book.filter_options()["category"]
        } == {
            "其他": 7,
            "装饰物": 334,
            "绿植": 70,
            "起居": 228,
            "户外布设": 77,
            "功能家具": 129,
            "硬装": 108,
        }
        sofa = book.by_id(780)
        assert sofa.name == "花叶拼布沙发"
        assert sofa.category == "起居"
        assert sofa.quality == "蓝色"
        assert sofa.series_name == "花叶拼布"
        assert sofa.acquire_method == "格连商店购买"
        assert book.by_id(1).name == "手工图桌"
    finally:
        await client.aclose()


async def test_every_furniture_icon_is_bundled() -> None:
    client = offline_client()
    try:
        book = await client.get_furniture()
        cache = ImageCache(BUNDLED_IMAGE_DIR, 0)
        for item in book.furniture:
            path = cache.path_for(item.icon)
            assert path.is_file(), item.name
            assert path.stat().st_size > 0, item.name
    finally:
        await client.aclose()


async def test_furniture_detail_and_catalog_render_without_network() -> None:
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")

    client = offline_client()
    try:
        env = ReplyEnv(client, Config(), fonts)
        detail = await reply_furniture("780", env)
        catalog = await reply_furniture("列表 起居", env)
        assert detail.startswith(PNG_MAGIC)
        assert catalog.startswith(PNG_MAGIC)
    finally:
        await client.aclose()


def test_snapshot_excludes_dynamic_shop_and_wishlist_fields() -> None:
    path = Path(__file__).parents[1] / "nonebot_plugin_bugu/catalog/offline_furniture.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["set"] == "beta"
    assert payload["snapshotDate"] == "2026-12-08"
    for item in payload["furniture"]:
        assert "todayShops" not in item
        assert "shelfShopCount" not in item
        assert "wishEnabled" not in item
        assert "shelfEnabled" not in item
