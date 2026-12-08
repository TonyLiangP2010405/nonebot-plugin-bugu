import asyncio

import pytest

from nonebot_plugin_bugu import warmup
from nonebot_plugin_bugu.api import BuguError
from nonebot_plugin_bugu.config import Config


class WarmClient:
    def __init__(self, data) -> None:
        self.data = data
        self.calls = 0
        self.forced = []

    async def preload_all(self, force: bool = False):
        self.calls += 1
        self.forced.append(force)
        return self.data


class FakeDriver:
    def __init__(self) -> None:
        self.startups = []
        self.shutdowns = []

    def on_startup(self, func) -> None:
        self.startups.append(func)

    def on_shutdown(self, func) -> None:
        self.shutdowns.append(func)


def test_refresh_interval_default() -> None:
    # 默认 TTL 6 小时 → 每 3 小时刷一次
    assert warmup.refresh_interval(Config()) == 3 * 60 * 60


def test_refresh_interval_floor() -> None:
    assert warmup.refresh_interval(Config(bugu_data_cache_ttl=3600)) == warmup.MIN_INTERVAL
    assert warmup.refresh_interval(Config(bugu_data_cache_ttl=0)) == warmup.MIN_INTERVAL


def test_refresh_interval_follows_ttl() -> None:
    assert warmup.refresh_interval(Config(bugu_data_cache_ttl=8 * 3600)) == 4 * 3600


async def test_refresh_once(starsea_data, recipe_book, neighbor_book, flower_book, furniture_book) -> None:
    data = {
        "starsea": starsea_data,
        "recipes": recipe_book,
        "neighbors": neighbor_book,
        "flowers": flower_book,
        "furniture": furniture_book,
    }
    client = WarmClient(data)
    result = await warmup.refresh_once(client)
    assert result is data
    assert client.calls == 1
    assert client.forced == [True]


def test_setup_registers_once(monkeypatch) -> None:
    import nonebot

    fake = FakeDriver()
    monkeypatch.setattr(nonebot, "get_driver", lambda: fake)
    warmup.setup()
    warmup.setup()
    assert len(fake.startups) == 1
    assert len(fake.shutdowns) == 1


async def test_loop_refreshes_repeatedly(monkeypatch) -> None:
    calls = {"n": 0}

    async def fake_refresh(client=None):
        calls["n"] += 1
        return {}

    monkeypatch.setattr(warmup, "refresh_once", fake_refresh)
    monkeypatch.setattr(warmup, "refresh_interval", lambda config: 0)
    monkeypatch.setattr(warmup, "get_client", lambda config=None: object())

    task = asyncio.create_task(warmup._run())
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls["n"] >= 2


async def test_loop_survives_errors(monkeypatch) -> None:
    calls = {"n": 0}

    async def flaky_refresh(client=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise BuguError("站点抽风")
        return {}

    monkeypatch.setattr(warmup, "refresh_once", flaky_refresh)
    monkeypatch.setattr(warmup, "refresh_interval", lambda config: 0)
    monkeypatch.setattr(warmup, "RETRY_INTERVAL", 0)
    monkeypatch.setattr(warmup, "get_client", lambda config=None: object())

    task = asyncio.create_task(warmup._run())
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls["n"] >= 2
