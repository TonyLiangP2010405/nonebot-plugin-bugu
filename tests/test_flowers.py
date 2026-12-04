import io

import pytest

from nonebot_plugin_bugu.collection import CollectionStore
from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.flowers import reply as flower_reply

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def make_env(fake_client, **overrides) -> ReplyEnv:
    return ReplyEnv(
        client=fake_client,
        config=Config(bugu_image_enabled=False, **overrides),
        fonts=None,
        user_id="100",
        store=CollectionStore(None),
    )


def test_parse(flower_book) -> None:
    assert len(flower_book.species) == 2
    assert len(flower_book.flowers) == 14
    assert len(flower_book.recipes) == 8


def test_flowers_of(flower_book) -> None:
    flowers = flower_book.flowers_of("百合")
    assert len(flowers) == 6
    assert {f.name for f in flowers} >= {"黄百合", "白百合", "青百合"}


def test_recipes_of(flower_book) -> None:
    recipes = flower_book.recipes_of("百合")
    assert len(recipes) == 3
    assert recipes[0].result


def test_parent_and_children(flower_book) -> None:
    parent = flower_book.parent_recipe("灿黄百合")
    assert parent is not None
    assert parent.parent1 and parent.parent2
    children = flower_book.child_recipes("黄百合")
    assert children and children[0].result == "灿黄百合"


def test_self_cross(flower_book) -> None:
    recipe = next(r for r in flower_book.recipes_of("百合") if r.is_self_cross)
    assert recipe.parent1 == recipe.parent2


def test_find_species_and_flower(flower_book) -> None:
    assert flower_book.find_species("百合") == "百合"
    assert flower_book.find_species("黄百合") == "百合"
    assert flower_book.find_species("不存在") is None
    assert flower_book.find_flower("黄百合").name == "黄百合"


def test_area_and_star_seed(flower_book) -> None:
    # 紫罗兰 fixture 里是「星海花种」产地
    assert flower_book.area_of("紫罗兰").startswith("星海花种")
    assert flower_book.is_star_seed("紫罗兰") is True
    assert flower_book.is_star_seed("百合") is False


def test_list_text(flower_book) -> None:
    text = flower_reply.list_text(flower_book)
    assert "2 个品种" in text
    assert "百合" in text


def test_species_text(flower_book) -> None:
    text = flower_reply.species_text(flower_book, "百合")
    assert "【百合】" in text
    assert "培育配方" in text
    assert "黄百合 × 白百合 → 灿黄百合" in text


def test_flower_text(flower_book) -> None:
    text = flower_reply.flower_text(flower_book, flower_book.find_flower("黄百合"))
    assert "【黄百合】" in text
    assert "基础花" in text
    assert "用于培育" in text


async def test_reply_list(fake_client) -> None:
    reply = await flower_reply.reply_flowers("", make_env(fake_client))
    assert "2 个品种" in reply


async def test_reply_species(fake_client) -> None:
    reply = await flower_reply.reply_flowers("百合", make_env(fake_client))
    assert "【百合】" in reply


async def test_reply_flower(fake_client) -> None:
    reply = await flower_reply.reply_flowers("黄百合", make_env(fake_client))
    assert "【黄百合】" in reply


async def test_reply_unknown(fake_client) -> None:
    reply = await flower_reply.reply_flowers("仙人掌", make_env(fake_client))
    assert "没找到" in reply


def _fonts():
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")


def test_render_card(flower_book) -> None:
    from PIL import Image

    from nonebot_plugin_bugu.features.flowers.render import render_flower_card

    buffer = io.BytesIO()
    Image.new("RGBA", (120, 120), (200, 180, 90, 255)).save(buffer, format="PNG")
    icons = {f.name: buffer.getvalue() for f in flower_book.flowers_of("百合")}
    png = render_flower_card(flower_book, "百合", icons, fonts=_fonts())
    assert png.startswith(PNG_MAGIC)

    with Image.open(io.BytesIO(png)) as img:
        assert img.width == 1040


def test_render_card_with_collection(flower_book) -> None:
    from nonebot_plugin_bugu.features.flowers.render import render_flower_card

    names = {f.name for f in flower_book.flowers_of("百合")}
    png = render_flower_card(flower_book, "百合", {}, fonts=_fonts(), collected=names)
    assert png.startswith(PNG_MAGIC)
