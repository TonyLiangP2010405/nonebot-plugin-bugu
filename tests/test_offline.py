import httpx
import pytest

from nonebot_plugin_bugu.api import BuguClient, BuguError
from nonebot_plugin_bugu.config import DEFAULT_API_BASE, Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.recipes.reply import reply_recipes


async def test_first_recipe_catalog_works_without_network() -> None:
    requests = []

    def unavailable(request: httpx.Request) -> httpx.Response:
        requests.append(request.url)
        raise httpx.ConnectError("site unreachable", request=request)

    client = BuguClient(api_base=DEFAULT_API_BASE, transport=httpx.MockTransport(unavailable))
    try:
        env = ReplyEnv(client, Config(bugu_image_enabled=False), None)
        reply = await reply_recipes("列表", env)
        assert "炒鲜蔬" in reply
        assert not requests
    finally:
        await client.aclose()


async def test_all_catalogs_remain_available_after_failed_refresh() -> None:
    client = BuguClient(
        api_base=DEFAULT_API_BASE,
        transport=httpx.MockTransport(lambda request: httpx.Response(503)),
    )
    try:
        with pytest.raises(BuguError, match="503"):
            await client.preload_all(force=True)
        data = await client.preload_all()
        assert data["recipes"].find_exact("烤米布丁")
        assert data["starsea"].find_map("H83")
        assert data["neighbors"].find("云果")
        assert data["flowers"].find_flower("白矮牵牛")
    finally:
        await client.aclose()


async def test_queries_keep_last_successful_refresh(recipes_payload) -> None:
    available = True

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.params["set"] == "beta"
        return httpx.Response(200, json=recipes_payload) if available else httpx.Response(503)

    client = BuguClient(
        api_base=DEFAULT_API_BASE, data_ttl=0, transport=httpx.MockTransport(respond),
    )
    try:
        local = await client.get_recipes()
        refreshed = await client.get_recipes(force=True)
        assert refreshed is not local
        assert refreshed.count == 10
        available = False
        with pytest.raises(BuguError, match="503"):
            await client.get_recipes(force=True)
        assert await client.get_recipes() is refreshed
    finally:
        await client.aclose()


async def test_image_requests_skip_unreachable_default_site() -> None:
    paths = []

    def unreachable(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        raise httpx.ConnectError("site unreachable", request=request)

    client = BuguClient(api_base=DEFAULT_API_BASE, transport=httpx.MockTransport(unreachable))
    try:
        with pytest.raises(BuguError, match="连不上"):
            await client.get_recipes(force=True)
        assert await client.get_image(DEFAULT_API_BASE + "/media/recipe.png") is None
        assert paths == ["/api/bootstrap", "/api/bootstrap"]
    finally:
        await client.aclose()
