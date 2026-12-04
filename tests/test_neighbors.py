import io

import pytest

from nonebot_plugin_bugu.collection import CollectionStore
from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.neighbors import reply as neighbor_reply

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def make_env(fake_client, **overrides) -> ReplyEnv:
    return ReplyEnv(
        client=fake_client,
        config=Config(bugu_image_enabled=False, **overrides),
        fonts=None,
        user_id="100",
        store=CollectionStore(None),
    )


def test_parse(neighbor_book) -> None:
    assert len(neighbor_book.neighbors) == 3
    names = [n.name for n in neighbor_book.neighbors]
    assert "云果" in names
    assert neighbor_book.icons.get("likes")


def test_profile_fields(neighbor_book) -> None:
    yunguo = neighbor_book.find("云果")
    assert yunguo is not None
    profile = yunguo.profile
    assert profile.origin == "禾夏"
    assert profile.job == "种植家"
    assert profile.birthday == "9月19日"
    assert profile.intro_title
    assert profile.intro_text
    assert len(profile.likes) >= 3
    assert len(profile.goodwill) >= 3
    assert len(profile.dislikes) >= 1
    assert profile.about


def test_entries(neighbor_book) -> None:
    yunguo = neighbor_book.find("云果")
    like = yunguo.profile.likes[0]
    assert like.name
    assert like.detail
    about = yunguo.profile.about[0]
    assert about.ability
    assert about.ability_text


def test_find(neighbor_book) -> None:
    assert neighbor_book.find("云果").name == "云果"
    assert neighbor_book.find("云").name == "云果"
    assert neighbor_book.find("不存在") is None


def test_list_text(neighbor_book) -> None:
    text = neighbor_reply.list_text(neighbor_book)
    assert "3 位友邻" in text
    assert "云果" in text
    assert "种植家" in text


def test_profile_text(neighbor_book) -> None:
    text = neighbor_reply.profile_text(neighbor_book.find("云果"))
    assert "【云果】" in text
    assert "禾夏" in text
    assert "粒粒皆辛苦" in text


def test_entries_text(neighbor_book) -> None:
    text = neighbor_reply.entries_text(neighbor_book.find("云果"), "likes")
    assert "喜爱" in text
    assert "外婆菜饭" in text


def test_about_text(neighbor_book) -> None:
    text = neighbor_reply.entries_text(neighbor_book.find("云果"), "about")
    assert "能力" in text
    assert "亲密度" in text


def test_intro_text(neighbor_book) -> None:
    text = neighbor_reply.intro_text(neighbor_book.find("云果"))
    assert "种植家" in text
    assert "「粒粒皆辛苦，蔬果配五谷」" in text


async def test_reply_list(fake_client) -> None:
    reply = await neighbor_reply.reply_neighbors("", make_env(fake_client))
    assert "3 位友邻" in reply


async def test_reply_profile(fake_client) -> None:
    reply = await neighbor_reply.reply_neighbors("云果", make_env(fake_client))
    assert "【云果】" in reply


async def test_reply_section(fake_client) -> None:
    reply = await neighbor_reply.reply_neighbors("云果 喜爱", make_env(fake_client))
    assert "外婆菜饭" in reply


async def test_reply_unknown(fake_client) -> None:
    reply = await neighbor_reply.reply_neighbors("路人甲", make_env(fake_client))
    assert "没找到" in reply


def _fonts():
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")


def test_render_card(neighbor_book) -> None:
    from PIL import Image

    from nonebot_plugin_bugu.features.neighbors.render import render_neighbor_card

    buffer = io.BytesIO()
    Image.new("RGBA", (400, 420), (180, 120, 60, 255)).save(buffer, format="PNG")
    yunguo = neighbor_book.find("云果")
    png = render_neighbor_card(
        neighbor_book, yunguo, {yunguo.portrait: buffer.getvalue()}, fonts=_fonts()
    )
    assert png.startswith(PNG_MAGIC)

    with Image.open(io.BytesIO(png)) as img:
        assert img.width == 1000


def test_render_card_without_portrait(neighbor_book) -> None:
    from nonebot_plugin_bugu.features.neighbors.render import render_neighbor_card

    yunguo = neighbor_book.find("云果")
    assert render_neighbor_card(neighbor_book, yunguo, {}, fonts=_fonts()).startswith(PNG_MAGIC)
