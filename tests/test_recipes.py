import io

import pytest

from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.recipes import reply as recipe_reply
from nonebot_plugin_bugu.features.recipes.search import (
    filter_summary,
    list_by_filter,
    parse_query,
    search,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def make_env(fake_client, **overrides) -> ReplyEnv:
    return ReplyEnv(
        client=fake_client,
        config=Config(bugu_image_enabled=False, **overrides),
        fonts=None,
    )


# ------------------------------------------------------------------ 数据


def test_parse_basics(recipe_book) -> None:
    assert recipe_book.count == 10
    assert recipe_book.recipes[0].number == 1
    assert recipe_book.recipes[0].display_name == "炒鲜蔬"
    assert recipe_book.filters["type"]
    assert recipe_book.aliases.get("水果") == "水果类"
    assert recipe_book.quality_colors.get("B")


def test_find_exact(recipe_book) -> None:
    assert recipe_book.find_exact("炒鲜蔬").number == 1
    assert recipe_book.find_exact("1").number == 1
    assert recipe_book.find_exact("001").number == 1
    assert recipe_book.find_exact("不存在") is None


def test_recipe_fields(recipe_book) -> None:
    recipe = recipe_book.find_exact("炒鲜蔬")
    assert recipe.type == "简单"
    assert recipe.quality == "B"
    assert recipe.kitchen.name == "煮锅"
    assert recipe.buff is not None and recipe.buff.name == "大力播洒"
    assert len(recipe.ingredients) == 2
    assert recipe.ingredients[0].label == "蔬菜类"


def test_pair_ingredient(recipe_book) -> None:
    recipe = recipe_book.find_exact("珍稀什锦砂锅")
    pair = [i for i in recipe.ingredients if i.is_pair]
    assert pair, "应有一个「A/B 二选一」的食材槽"
    assert pair[0].label == "素食/荤菜"


def test_incomplete_recipe(recipe_book) -> None:
    recipe = recipe_book.by_number(49)
    assert recipe is not None
    assert recipe.incomplete is True
    assert recipe.display_name == "？？？"


def test_miracle_recipe(recipe_book) -> None:
    recipe = recipe_book.by_number(114)
    assert recipe.is_miracle is True
    assert recipe.kitchen is None
    assert recipe.ingredients == []


def test_neighbor_recipe(recipe_book) -> None:
    recipe = recipe_book.by_number(47)
    assert recipe.neighbor is not None
    assert recipe.neighbor.name


# ------------------------------------------------------------------ 搜索


def test_parse_query(recipe_book) -> None:
    parsed = parse_query(recipe_book, "煮锅 苹果")
    assert parsed.keywords == ["苹果"]
    assert parsed.filters == {"kitchen": {"煮锅"}}


def test_search_by_ingredient(recipe_book) -> None:
    hits, _ = search(recipe_book, "苹果")
    numbers = [hit.recipe.number for hit in hits]
    assert 78 in numbers
    assert 47 in numbers
    by_ingredient = [hit for hit in hits if "ingredient" in hit.reasons]
    assert [hit.recipe.number for hit in by_ingredient] == [78]


def test_search_by_name(recipe_book) -> None:
    hits, _ = search(recipe_book, "苹果冰")
    assert [hit.recipe.number for hit in hits] == [47]


def test_search_by_number(recipe_book) -> None:
    hits, _ = search(recipe_book, "47")
    assert [hit.recipe.number for hit in hits] == [47]


def test_search_with_filter(recipe_book) -> None:
    hits, _ = search(recipe_book, "煮锅 苹果")
    assert [hit.recipe.number for hit in hits] == [47]


def test_search_by_type_filter(recipe_book) -> None:
    hits, _ = search(recipe_book, "秘制")
    assert [hit.recipe.number for hit in hits] == [8, 47]


def test_search_alias(recipe_book) -> None:
    hits, _ = search(recipe_book, "水果")
    assert hits


def test_list_by_filter(recipe_book) -> None:
    recipes = list_by_filter(recipe_book, "kitchen", "煮锅")
    assert all(r.kitchen and r.kitchen.name == "煮锅" for r in recipes)


def test_filter_summary(recipe_book) -> None:
    parsed = parse_query(recipe_book, "煮锅 苹果")
    assert "厨具：煮锅" in filter_summary(parsed.filters)


# ------------------------------------------------------------------ 文案


def test_stats_text(recipe_book) -> None:
    text = recipe_reply.stats_text(recipe_book)
    assert "共 10 道" in text
    assert "简单" in text


def test_recipe_text(recipe_book) -> None:
    text = recipe_reply.recipe_text(recipe_book, recipe_book.find_exact("炒鲜蔬"))
    assert "【炒鲜蔬】#001" in text
    assert "煮锅" in text
    assert "大力播洒" in text
    assert "蔬菜类" in text


def test_list_text(recipe_book) -> None:
    hits, _ = search(recipe_book, "苹果")
    text = recipe_reply.list_text(recipe_book, hits, "苹果")
    assert "可用「苹果」烹饪" in text
    assert "名称里有「苹果」" in text


def test_filter_text(recipe_book) -> None:
    text = recipe_reply.filter_text(recipe_book, "kitchen", "煮锅")
    assert "厨具「煮锅」" in text


# ------------------------------------------------------------------ 命令


async def test_reply_recipes_stats(fake_client) -> None:
    reply = await recipe_reply.reply_recipes("", make_env(fake_client))
    assert "共 10 道" in reply


async def test_reply_recipes_by_name(fake_client) -> None:
    reply = await recipe_reply.reply_recipes("炒鲜蔬", make_env(fake_client))
    assert "【炒鲜蔬】" in reply


async def test_reply_recipes_by_number(fake_client) -> None:
    reply = await recipe_reply.reply_recipes("47", make_env(fake_client))
    assert "竹香苹果冰" in reply


async def test_reply_recipes_filter_only(fake_client) -> None:
    reply = await recipe_reply.reply_recipes("煮锅", make_env(fake_client))
    assert "厨具「煮锅」" in reply


async def test_reply_recipes_not_found(fake_client) -> None:
    reply = await recipe_reply.reply_recipes("不存在的菜", make_env(fake_client))
    assert "没找到" in reply


async def test_reply_search_usage(fake_client) -> None:
    env = make_env(fake_client)
    reply = await recipe_reply.reply_search("", env)
    assert "菜谱查" in reply
    assert fake_client.calls["recipes"] == 0


async def test_reply_search_lists(fake_client) -> None:
    reply = await recipe_reply.reply_search("秘制", make_env(fake_client))
    assert "命中 2 道" in reply


# ------------------------------------------------------------------ 渲染


def _png(size=(188, 188)):
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGBA", size, (200, 160, 80, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


def _fonts():
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        return resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")


def test_render_recipe_card(recipe_book) -> None:
    from nonebot_plugin_bugu.features.recipes.render import render_recipe_card

    recipe = recipe_book.find_exact("竹香苹果冰")
    png = render_recipe_card(recipe_book, recipe, {}, fonts=_fonts())
    assert png.startswith(PNG_MAGIC)
    from PIL import Image

    with Image.open(io.BytesIO(png)) as img:
        assert img.width == 1000


def test_render_incomplete_card(recipe_book) -> None:
    from nonebot_plugin_bugu.features.recipes.render import render_recipe_card

    recipe = recipe_book.by_number(49)
    assert render_recipe_card(recipe_book, recipe, {}, fonts=_fonts()).startswith(PNG_MAGIC)


def test_render_miracle_card(recipe_book) -> None:
    from nonebot_plugin_bugu.features.recipes.render import render_recipe_card

    recipe = recipe_book.by_number(114)
    assert render_recipe_card(recipe_book, recipe, {}, fonts=_fonts()).startswith(PNG_MAGIC)


def test_catalog_text(recipe_book) -> None:
    text = recipe_reply.catalog_text(recipe_book, page=1, per_page=4)
    assert "菜谱列表" in text
    assert "第 1/3 页" in text
    assert "#001" in text


def test_catalog_text_page_two(recipe_book) -> None:
    first = recipe_reply.catalog_text(recipe_book, page=1, per_page=4)
    second = recipe_reply.catalog_text(recipe_book, page=2, per_page=4)
    assert first != second
    assert "第 2/3 页" in second


def test_catalog_text_filtered(recipe_book) -> None:
    text = recipe_reply.catalog_text(recipe_book, "煮锅")
    assert "菜谱列表 · 煮锅" in text


def test_catalog_text_empty(recipe_book) -> None:
    text = recipe_reply.catalog_text(recipe_book, "不存在的筛选")
    assert "没找到" in text


def test_suggest_recipes(recipe_book) -> None:
    assert recipe_reply.suggest_recipes(recipe_book, "炒鲜疏")


async def test_reply_catalog_image(fake_client, recipe_book) -> None:
    import io

    from PIL import Image

    from nonebot_plugin_bugu.config import Config as Cfg
    from nonebot_plugin_bugu.features.common import ReplyEnv
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")

    buffer = io.BytesIO()
    Image.new("RGBA", (188, 188), (200, 160, 80, 255)).save(buffer, format="PNG")
    fake_client.images = {r.dish: buffer.getvalue() for r in recipe_book.recipes if r.dish}

    env = ReplyEnv(client=fake_client, config=Cfg(), fonts=fonts)
    reply = await recipe_reply.reply_recipes("列表 简单", env)
    assert isinstance(reply, bytes)
    assert reply.startswith(PNG_MAGIC)


async def test_reply_random_with_filter(fake_client) -> None:
    reply = await recipe_reply.reply_recipes("随机 简单", make_env(fake_client))
    assert "【" in reply
