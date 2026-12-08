import io

import pytest

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _fonts():
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")


def test_render_help_card() -> None:
    from PIL import Image

    from nonebot_plugin_bugu.help_card import SECTIONS, render_help_card

    png = render_help_card("/", fonts=_fonts())
    assert png.startswith(PNG_MAGIC)

    with Image.open(io.BytesIO(png)) as img:
        assert img.width == 1280
        assert img.height > 600

    # 每个模块都要有入口，且命令写成完整例子（不含占位括号）
    text = " ".join(cmd for section in SECTIONS for cmd, _ in section["items"])
    for word in ("菜谱 列表", "星海地图", "星海点位", "友邻 云果", "鲜花 百合", "家具 列表"):
        assert word in text
    assert "[" not in text and "]" not in text


def test_render_help_card_custom_prefix() -> None:
    from nonebot_plugin_bugu.help_card import render_help_card

    png = render_help_card("!", fonts=_fonts())
    assert png.startswith(PNG_MAGIC)


async def test_help_reply_is_image(fake_client) -> None:
    from nonebot_plugin_bugu import commands
    from nonebot_plugin_bugu.config import Config
    from nonebot_plugin_bugu.features.common import ReplyEnv

    fonts = _fonts()
    env = ReplyEnv(client=fake_client, config=Config(), fonts=fonts)
    reply = await commands._help_reply("", env)
    assert isinstance(reply, bytes)
    assert reply.startswith(PNG_MAGIC)


async def test_help_reply_falls_back_to_text(fake_client) -> None:
    from nonebot_plugin_bugu import commands
    from nonebot_plugin_bugu.config import Config
    from nonebot_plugin_bugu.features.common import ReplyEnv

    env = ReplyEnv(client=fake_client, config=Config(bugu_image_enabled=False), fonts=None)
    reply = await commands._help_reply("", env)
    assert isinstance(reply, str)
    assert "/布谷" in reply or "布谷工具箱" in reply
