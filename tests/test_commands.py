import pytest

from nonebot_plugin_bugu.config import Config


@pytest.fixture
def text_config():
    return Config(bugu_image_enabled=False, bugu_cooldown_seconds=0)


def _patch(monkeypatch, fake_client, config):
    from nonebot_plugin_bugu import commands

    monkeypatch.setattr(commands, "get_config", lambda: config)
    monkeypatch.setattr(commands, "get_client", lambda cfg=None: fake_client)
    monkeypatch.setattr(commands, "get_fonts", lambda cfg=None: None)
    return commands


async def test_help_matcher(app, make_event, fake_client, text_config, monkeypatch) -> None:
    commands = _patch(monkeypatch, fake_client, text_config)
    expected = commands.help_text()

    async with app.test_matcher(commands.bugu) as ctx:
        bot = ctx.create_bot()
        event = make_event("/布谷", user_id=300001)
        ctx.receive_event(bot, event)
        ctx.should_call_send(event, expected, None)


async def test_recipe_matcher(app, make_event, fake_client, text_config, monkeypatch) -> None:
    commands = _patch(monkeypatch, fake_client, text_config)

    async with app.test_matcher(commands.recipe) as ctx:
        bot = ctx.create_bot()
        event = make_event("/菜谱 炒鲜蔬", user_id=300002)
        ctx.receive_event(bot, event)
        ctx.should_call_send(event, commands.recipe_feature.recipe_text(
            fake_client.recipes, fake_client.recipes.find_exact("炒鲜蔬")
        ), None)


async def test_starsea_map_matcher(app, make_event, fake_client, text_config, monkeypatch) -> None:
    commands = _patch(monkeypatch, fake_client, text_config)

    async with app.test_matcher(commands.starsea_map) as ctx:
        bot = ctx.create_bot()
        event = make_event("/星海地图 H83", user_id=300003)
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            commands.starsea_feature.map_text(fake_client.starsea, fake_client.starsea.maps[0]),
            None,
        )


async def test_furniture_matcher(app, make_event, fake_client, text_config, monkeypatch) -> None:
    commands = _patch(monkeypatch, fake_client, text_config)

    async with app.test_matcher(commands.furniture) as ctx:
        bot = ctx.create_bot()
        event = make_event("/家具 花叶拼布沙发", user_id=300004)
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            commands.furniture_feature.furniture_text(fake_client.furniture.find_exact("花叶拼布沙发")),
            None,
        )


async def test_furniture_search_matcher(app, make_event, fake_client, text_config, monkeypatch) -> None:
    commands = _patch(monkeypatch, fake_client, text_config)

    async with app.test_matcher(commands.furniture_search) as ctx:
        bot = ctx.create_bot()
        event = make_event("/家具查 制作台", user_id=300005)
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            commands.furniture_feature.list_text(
                fake_client.furniture,
                [fake_client.furniture.by_id(1), fake_client.furniture.by_id(33)],
                "制作台",
            ),
            None,
        )


async def test_refresh_matcher(app, make_event, fake_client, text_config, monkeypatch) -> None:
    commands = _patch(monkeypatch, fake_client, text_config)

    async def preload_all(force: bool = False):
        return {
            "starsea": fake_client.starsea,
            "recipes": fake_client.recipes,
            "neighbors": fake_client.neighbors,
            "flowers": fake_client.flowers,
            "furniture": fake_client.furniture,
        }

    monkeypatch.setattr(fake_client, "preload_all", preload_all, raising=False)

    async with app.test_matcher(commands.refresh) as ctx:
        bot = ctx.create_bot()
        event = make_event("/布谷刷新", user_id=10001)
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            "已刷新：菜谱 10 道 · 星海 1 图 3 点位 9 物种 · 友邻 3 位 · 鲜花 2 品种 14 朵 · 家具 3 件，清掉 0 张缓存图片",
            None,
        )
