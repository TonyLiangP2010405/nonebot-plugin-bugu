import pytest

from nonebot_plugin_bugu.api import BuguClient
from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features.common import IllustratedReply, ReplyEnv
from nonebot_plugin_bugu.features.flowers import reply as flowers
from nonebot_plugin_bugu.features.furniture import reply as furniture
from nonebot_plugin_bugu.features.neighbors import reply as neighbors
from nonebot_plugin_bugu.features.recipes import reply as recipes
from nonebot_plugin_bugu.features.starsea import reply as starsea
from nonebot_plugin_bugu.fonts import FontError, resolve_fonts


@pytest.mark.parametrize(
    ("handler", "query", "copy_value"),
    [
        (recipes.reply_search, "苹果", "#"),
        (furniture.reply_search, "花叶拼布", "花叶拼布"),
        (starsea.reply_search, "三色锦鲤", "星海点位"),
        (starsea.reply_search, "河鱼", "星海点位"),
        (starsea.reply_map, "", "星海地图"),
        (flowers.reply_flowers, "黄百合", "黄百合"),
        (flowers.reply_flowers, "", ""),
        (neighbors.reply_neighbors, "", ""),
        (neighbors.reply_neighbors, "蛮蛮 反感", ""),
    ],
)
async def test_offline_results_with_bundled_images(handler, query, copy_value):
    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")
    config = Config()
    client = BuguClient(api_base=config.bugu_api_base)
    try:
        reply = await handler(query, ReplyEnv(client=client, config=config, fonts=fonts))
        assert isinstance(reply, IllustratedReply)
        assert all(card.startswith(b"\x89PNG\r\n\x1a\n") for card in reply.cards)
        assert copy_value in reply.copy_text
        text = await handler(query, ReplyEnv(client=client, config=config, fonts=None))
        assert reply.fallback == text
    finally:
        await client.aclose()


@pytest.mark.parametrize("text_only", [False, True])
async def test_furniture_search_sends_art_and_separate_copy(
    app, make_event, monkeypatch, text_only
):
    from nonebot.adapters.onebot.v11 import Message, MessageSegment

    from nonebot_plugin_bugu import commands

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")
    config = Config(bugu_cooldown_seconds=0)
    client = BuguClient(api_base=config.bugu_api_base)
    monkeypatch.setattr(commands, "get_config", lambda: config)
    monkeypatch.setattr(commands, "get_client", lambda config=None: client)
    monkeypatch.setattr(commands, "get_fonts", lambda config=None: fonts)
    query = "花叶拼布"
    try:
        expected = await furniture.reply_search(query, ReplyEnv(client, config, fonts))
        assert isinstance(expected, IllustratedReply)
        async with app.test_matcher(commands.furniture_search) as ctx:
            bot = ctx.create_bot()
            suffix = " --文字" if text_only else ""
            event = make_event(f"/家具查 {query}{suffix}")
            ctx.receive_event(bot, event)
            if text_only:
                ctx.should_call_send(event, expected.fallback, None)
            else:
                ctx.should_call_send(
                    event, Message([MessageSegment.image(card) for card in expected.cards]), None
                )
                ctx.should_call_send(event, Message(MessageSegment.text(expected.copy_text)), None)
    finally:
        await client.aclose()
