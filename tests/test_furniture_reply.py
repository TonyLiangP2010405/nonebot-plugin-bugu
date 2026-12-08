from dataclasses import replace

import pytest

from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.furniture.data import FurnitureBook
from nonebot_plugin_bugu.features.furniture.reply import reply_furniture, reply_search


def text_env(fake_client) -> ReplyEnv:
    return ReplyEnv(fake_client, Config(bugu_image_enabled=False, bugu_cooldown_seconds=0), None)


async def test_stats_and_detail_text_include_stable_fields(fake_client) -> None:
    env = text_env(fake_client)

    stats = await reply_furniture("", env)
    assert "共 3 件" in stats
    assert "其他 2" in stats and "起居 1" in stats
    assert "/家具 列表" in stats

    detail = await reply_furniture("780", env)
    for expected in (
        "【花叶拼布沙发】#780",
        "分类：起居",
        "品质：蓝色",
        "细分类型：座椅",
        "套组：花叶拼布",
        "颜色：橙色、黄色",
        "材质：布艺",
        "获取途径：格连商店购买",
        "拼出柔软，拼出可爱。",
    ):
        assert expected in detail
    assert await reply_furniture("花叶拼布沙发", env) == detail


async def test_missing_optional_fields_are_explicit(fake_client) -> None:
    detail = await reply_furniture("烹饪台", text_env(fake_client))

    for field in ("套组", "描述", "颜色", "材质"):
        assert f"{field}：待核实" in detail


async def test_catalog_filters_and_clamps_pages(fake_client) -> None:
    template = fake_client.furniture.furniture[0]
    fake_client.furniture = FurnitureBook(
        furniture=[replace(template, id=100 + index, name=f"测试家具{index:02d}") for index in range(31)]
    )
    env = text_env(fake_client)

    second = await reply_furniture("列表 2", env)
    assert "第 2/3 页" in second
    assert "测试家具15" in second and "测试家具29" in second
    assert "测试家具14" not in second and "测试家具00" not in second

    last = await reply_furniture("列表 99", env)
    assert "第 3/3 页" in last
    assert "测试家具30" in last

    filtered = await reply_furniture("列表 起居", env)
    assert "没找到" in filtered
    assert "花叶拼布沙发" not in filtered


async def test_filtered_catalog_uses_original_book(fake_client) -> None:
    reply = await reply_furniture("列表 起居 蓝色", text_env(fake_client))

    assert "共 1 件" in reply
    assert "花叶拼布沙发" in reply
    assert "手工图桌" not in reply


async def test_random_honors_filter(fake_client, monkeypatch) -> None:
    monkeypatch.setattr("nonebot_plugin_bugu.features.furniture.reply.random.choice", lambda items: items[0])

    reply = await reply_furniture("随机 起居", text_env(fake_client))

    assert "【花叶拼布沙发】" in reply
    assert await reply_furniture("随机 不存在", text_env(fake_client)) == "没找到符合「不存在」的家具，换个条件试试。"


async def test_search_unique_multiple_empty_and_suggestions(fake_client) -> None:
    env = text_env(fake_client)

    assert "【花叶拼布沙发】" in await reply_search("沙发", env)
    multiple = await reply_search("制作台", env)
    assert "命中 2 件" in multiple
    assert "手工图桌" in multiple and "烹饪台" in multiple
    assert "/家具查 <" in await reply_search("", env)

    missing = await reply_furniture("烹任台", env)
    assert "没找到" in missing
    assert "是不是在找：烹饪台" in missing


async def test_image_mode_returns_png_for_detail_and_catalog(fake_client, furniture_book) -> None:
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")
    env = ReplyEnv(fake_client, Config(), fonts)

    assert (await reply_furniture("花叶拼布沙发", env)).startswith(b"\x89PNG\r\n\x1a\n")
    assert (await reply_furniture("列表", env)).startswith(b"\x89PNG\r\n\x1a\n")
