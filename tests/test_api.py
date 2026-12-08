import io
import time

import httpx
import pytest

from nonebot_plugin_bugu.api import BuguClient, BuguError, ImageCache

BASE = "https://example.test"
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00"
    b"\x00\x00IEND\xaeB`\x82"
)


def make_client(handler, **kwargs) -> BuguClient:
    return BuguClient(
        api_base=BASE,
        timeout=5,
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def route(payloads: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        payload = payloads.get(request.url.path)
        if payload is None:
            return httpx.Response(404)
        return httpx.Response(200, json=payload)

    return handler


@pytest.fixture
def payloads(starsea_payload, recipes_payload, neighbors_payload, flowers_payload, furniture_payload):
    return {
        "/api/starsea": starsea_payload,
        "/api/bootstrap": recipes_payload,
        "/api/neighbors": neighbors_payload,
        "/api/flowers": flowers_payload,
        "/api/furniture": furniture_payload,
    }


@pytest.mark.parametrize(
    ("method", "attr"),
    [
        ("get_starsea", "starsea"),
        ("get_recipes", "recipes"),
        ("get_neighbors", "neighbors"),
        ("get_flowers", "flowers"),
        ("get_furniture", "furniture"),
    ],
)
async def test_each_endpoint(payloads, method: str, attr: str) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return route(payloads)(request)

    client = make_client(handler, data_ttl=3600)
    first = await getattr(client, method)()
    second = await getattr(client, method)()
    assert calls["n"] == 1
    assert first is second
    assert first is not None
    await client.aclose()


async def test_cache_expiry(payloads) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return route(payloads)(request)

    client = make_client(handler, data_ttl=0)
    await client.get_starsea()
    await client.get_starsea()
    assert calls["n"] == 2
    await client.get_starsea(force=True)
    assert calls["n"] == 3
    await client.aclose()


async def test_preload_all(payloads) -> None:
    client = make_client(route(payloads))
    data = await client.preload_all()
    assert set(data) == {"starsea", "recipes", "neighbors", "flowers", "furniture"}
    assert data["recipes"].count == 10
    assert data["furniture"].count == 3
    await client.aclose()


async def test_rate_limited() -> None:
    client = make_client(lambda request: httpx.Response(429, json={"error": "慢点"}))
    with pytest.raises(BuguError) as excinfo:
        await client.get_starsea()
    assert "429" in excinfo.value.message
    await client.aclose()


async def test_server_error() -> None:
    client = make_client(lambda request: httpx.Response(503))
    with pytest.raises(BuguError) as excinfo:
        await client.get_recipes()
    assert "503" in excinfo.value.message
    await client.aclose()


async def test_not_json() -> None:
    client = make_client(lambda request: httpx.Response(200, text="<html>gateway</html>"))
    with pytest.raises(BuguError) as excinfo:
        await client.get_neighbors()
    assert "JSON" in excinfo.value.message
    await client.aclose()


async def test_api_error_field() -> None:
    client = make_client(lambda request: httpx.Response(200, json={"error": "数据库没建好"}))
    with pytest.raises(BuguError) as excinfo:
        await client.get_flowers()
    assert "数据库没建好" in excinfo.value.message
    await client.aclose()


async def test_starsea_not_ready() -> None:
    client = make_client(lambda request: httpx.Response(200, json={"ready": False}))
    with pytest.raises(BuguError) as excinfo:
        await client.get_starsea()
    assert "还没建好" in excinfo.value.message
    await client.aclose()


# ------------------------------------------------------------------ 图片


async def test_image_disk_cache(tmp_path) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, content=PNG)

    cache = ImageCache(tmp_path, ttl=3600)
    client = make_client(handler, image_cache=cache)
    first = await client.get_image(f"{BASE}/a.png")
    second = await client.get_image(f"{BASE}/a.png")
    assert calls["n"] == 1
    assert first == PNG and second == PNG
    assert cache.path_for(f"{BASE}/a.png").is_file()

    client2 = make_client(handler, image_cache=cache)
    assert await client2.get_image(f"{BASE}/a.png") == PNG
    assert calls["n"] == 1
    await client.aclose()
    await client2.aclose()


async def test_image_failure_returns_none(tmp_path) -> None:
    client = make_client(
        lambda request: httpx.Response(404), image_cache=ImageCache(tmp_path, ttl=3600)
    )
    assert await client.get_image(f"{BASE}/missing.png") is None
    assert await client.get_image("") is None
    await client.aclose()


async def test_get_images_dedup(tmp_path) -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, content=PNG)

    client = make_client(handler, image_cache=ImageCache(tmp_path, ttl=3600))
    result = await client.get_images([f"{BASE}/a.png", f"{BASE}/a.png", f"{BASE}/b.png", ""])
    assert set(result) == {f"{BASE}/a.png", f"{BASE}/b.png"}
    assert sorted(seen) == ["/a.png", "/b.png"]
    await client.aclose()


def test_image_cache_ttl(tmp_path) -> None:
    cache = ImageCache(tmp_path, ttl=60)
    cache.write(f"{BASE}/old.png", PNG)
    assert cache.read(f"{BASE}/old.png") == PNG

    path = cache.path_for(f"{BASE}/old.png")
    old = time.time() - 3600
    import os

    os.utime(path, (old, old))
    assert cache.read(f"{BASE}/old.png") is None
    assert cache.read(f"{BASE}/old.png", ignore_ttl=True) == PNG


def test_image_cache_suffix(tmp_path) -> None:
    cache = ImageCache(tmp_path, ttl=60)
    assert cache.path_for(f"{BASE}/a.png?v=1").suffix == ".png"
    assert cache.path_for(f"{BASE}/a.jpg").suffix == ".jpg"
    assert cache.path_for(f"{BASE}/a").suffix == ".png"
    assert cache.path_for(f"{BASE}/a.webp?x=1").suffix == ".webp"


def test_image_cache_clear(tmp_path) -> None:
    cache = ImageCache(tmp_path, ttl=60)
    cache.write(f"{BASE}/a.png", PNG)
    cache.write(f"{BASE}/b.png", PNG)
    assert cache.clear() == 2
    assert cache.clear() == 0
    assert io.BytesIO(PNG).read(8) == b"\x89PNG\r\n\x1a\n"
