import io

import pytest

from nonebot_plugin_bugu_starsea.config import Config

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class FakeClient:
    """不出网的客户端替身。"""

    def __init__(self, data, images=None) -> None:
        self._data = data
        self.images = images or {}
        self.image_cache = None
        self.data_calls = 0

    async def get_data(self, force: bool = False):
        self.data_calls += 1
        return self._data

    async def get_image(self, url: str):
        return self.images.get(url)

    async def get_images(self, urls, concurrency: int = 8):
        return {url: self.images.get(url) for url in dict.fromkeys(urls)}


def make_env(data, images=None, **overrides):
    from nonebot_plugin_bugu_starsea.commands import ReplyEnv

    config = Config(bugu_image_enabled=False, **overrides)
    return ReplyEnv(client=FakeClient(data, images), config=config, fonts=None)


def _png(size=(400, 225)):
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGBA", size, (20, 40, 80, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


async def test_reply_map_list(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_map

    reply = await reply_map("", make_env(starsea_data))
    assert isinstance(reply, str)
    assert "禾夏H83区" in reply


async def test_reply_map_by_code(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_map

    reply = await reply_map("H83", make_env(starsea_data))
    assert isinstance(reply, str)
    assert "【禾夏H83区】" in reply


async def test_reply_map_falls_back_to_smart(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_map

    reply = await reply_map("黑紫蛱蝶", make_env(starsea_data))
    assert isinstance(reply, str)
    assert "黑紫蛱蝶" in reply and "金色品质" in reply


async def test_reply_map_not_found(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_map

    reply = await reply_map("完全不存在的区域", make_env(starsea_data))
    assert isinstance(reply, str)
    assert "没找到" in reply


async def test_reply_point_usage(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_point

    env = make_env(starsea_data)
    reply = await reply_point("", env)
    assert "用法" in reply
    assert env.client.data_calls == 0  # 帮助类回复不拉数据


async def test_reply_point_detail(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_point

    reply = await reply_point("迷途小屋之屿", make_env(starsea_data))
    assert "【迷途小屋之屿】" in reply
    assert "疆星步甲" in reply


async def test_reply_point_by_partial_name(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_point

    reply = await reply_point("迷途", make_env(starsea_data))
    assert "【迷途小屋之屿】" in reply


async def test_reply_point_not_found(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_point

    reply = await reply_point("恐龙之屿", make_env(starsea_data))
    assert "没找到" in reply


async def test_reply_search_usage(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_search

    env = make_env(starsea_data)
    reply = await reply_search("", env)
    assert "用法" in reply
    assert env.client.data_calls == 0


async def test_reply_search_species(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_search

    reply = await reply_search("黑紫蛱蝶", make_env(starsea_data))
    assert "黑紫蛱蝶" in reply
    assert "出现在 1 个点位" in reply


async def test_reply_search_keyword(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_search

    reply = await reply_search("苹果", make_env(starsea_data))
    assert "搜索「苹果」" in reply
    assert "迷途小屋之屿" in reply


async def test_reply_search_nothing(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_search

    reply = await reply_search("查无此物", make_env(starsea_data))
    assert "没找到" in reply


async def test_reply_smart_help(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_smart

    env = make_env(starsea_data)
    for arg in ("", "帮助", "help", "?"):
        reply = await reply_smart(arg, env)
        assert "/星海地图" in reply
    assert env.client.data_calls == 0


async def test_reply_smart_subcommands(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_smart

    env = make_env(starsea_data)
    assert "1 个区域" in await reply_smart("地图", env)
    assert "【禾夏H83区】" in await reply_smart("地图 H83", env)
    assert "【迷途小屋之屿】" in await reply_smart("点位 迷途小屋之屿", env)
    assert "搜索「苹果」" in await reply_smart("查 苹果", env)


async def test_reply_smart_routing(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import reply_smart

    env = make_env(starsea_data)
    assert "【禾夏H83区】" in await reply_smart("H83", env)
    assert "【迷途小屋之屿】" in await reply_smart("迷途小屋之屿", env)
    assert "金色品质" in await reply_smart("黑紫蛱蝶", env)
    assert "没找到" in await reply_smart("完全不存在的词汇", env)


async def test_reply_map_image(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import ReplyEnv, _as_segment, reply_map
    from nonebot_plugin_bugu_starsea.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")

    sea_map = starsea_data.maps[0]
    env = ReplyEnv(
        client=FakeClient(starsea_data, {sea_map.image: _png()}),
        config=Config(),
        fonts=fonts,
    )
    reply = await reply_map("H83", env)
    assert isinstance(reply, bytes)
    assert reply.startswith(PNG_MAGIC)

    segment = _as_segment(reply)
    assert segment.type == "image"
    assert segment.data["file"].startswith("base64://")


async def test_reply_point_image_degrades_without_assets(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.commands import ReplyEnv, reply_point
    from nonebot_plugin_bugu_starsea.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")

    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    env = ReplyEnv(
        client=FakeClient(starsea_data, {point.header: _png((396, 166))}),
        config=Config(),
        fonts=fonts,
    )
    reply = await reply_point("迷途小屋之屿", env)
    # 图标没下到也能出图（用等级字母占位）
    assert isinstance(reply, bytes)
    assert reply.startswith(PNG_MAGIC)


async def test_help_matcher(app, make_event) -> None:
    from nonebot_plugin_bugu_starsea import commands

    commands._cooldown._last.clear()
    expected = commands.textlib.help_text("/")
    async with app.test_matcher(commands.starsea) as ctx:
        bot = ctx.create_bot()
        event = make_event("/星海", user_id=200001)
        ctx.receive_event(bot, event)
        ctx.should_call_send(event, expected, None)


async def test_unknown_argument_still_replies(app, make_event, starsea_data, monkeypatch) -> None:
    from nonebot_plugin_bugu_starsea import commands

    commands._cooldown._last.clear()
    client = FakeClient(starsea_data)
    monkeypatch.setattr(commands, "get_client", lambda config=None: client)

    async with app.test_matcher(commands.starsea_map) as ctx:
        bot = ctx.create_bot()
        event = make_event("/星海地图 H83", user_id=200002)
        ctx.receive_event(bot, event)
        ctx.should_call_send(event, commands.textlib.map_text(starsea_data, starsea_data.maps[0]), None)


async def test_refresh_command(app, make_event, starsea_data, monkeypatch) -> None:
    from nonebot_plugin_bugu_starsea import commands

    client = FakeClient(starsea_data)
    monkeypatch.setattr(commands, "get_client", lambda config=None: client)

    async with app.test_matcher(commands.starsea_refresh) as ctx:
        bot = ctx.create_bot()
        event = make_event("/星海刷新", user_id=10001)
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            "已刷新：1 个区域 / 3 个点位 / 9 种物种，清掉 0 张缓存图片",
            None,
        )
