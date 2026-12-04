import pytest

from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features.common import ReplyEnv
from nonebot_plugin_bugu.features.starsea import reply as starsea_reply
from nonebot_plugin_bugu.features.starsea.search import search_points

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def make_env(fake_client, **overrides) -> ReplyEnv:
    return ReplyEnv(
        client=fake_client,
        config=Config(bugu_image_enabled=False, **overrides),
        fonts=None,
    )


def test_helper_text() -> None:
    text = starsea_reply.helper_text()
    assert "/星海地图" in text
    assert "/星海点位" in text


def test_map_list_text(starsea_data) -> None:
    text = starsea_reply.map_list_text(starsea_data)
    assert "1 个区域" in text
    assert "禾夏H83区" in text


def test_map_text(starsea_data) -> None:
    text = starsea_reply.map_text(starsea_data, starsea_data.maps[0])
    assert "【禾夏H83区】" in text
    assert "迷途小屋之屿" in text
    assert "9 种" in text


def test_point_text(starsea_data) -> None:
    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    text = starsea_reply.point_text(starsea_data, sea_map, point)
    assert "【迷途小屋之屿】昆虫" in text
    assert "9 种可采集物" in text
    assert "疆星步甲(S)" in text
    assert "黑紫蛱蝶(S·特产)" in text


def test_point_text_station(starsea_data) -> None:
    sea_map = starsea_data.maps[0]
    station = next(p for p in sea_map.points if p.name == "禾夏H83区")
    text = starsea_reply.point_text(starsea_data, sea_map, station)
    assert "传送点" in text
    assert "伊佐奇" in text


def test_point_text_special(starsea_data) -> None:
    sea_map = starsea_data.maps[0]
    door = next(p for p in sea_map.points if p.type == "StarDoor")
    text = starsea_reply.point_text(starsea_data, sea_map, door)
    assert "星门" in text
    assert "通往其他星球的门" in text


def test_species_text(starsea_data) -> None:
    species = next(sp for sp in starsea_data.species.values() if sp.name == "黑紫蛱蝶")
    text = starsea_reply.species_text(starsea_data, species)
    assert "黑紫蛱蝶" in text
    assert "金色品质" in text
    assert "星屿特产" in text
    assert "迷途小屋之屿" in text


def test_search_text(starsea_data) -> None:
    hits = search_points(starsea_data, "昆虫")
    text = starsea_reply.search_text(starsea_data, hits, "昆虫", limit=12)
    assert "搜索「昆虫」" in text
    assert "命中 1 个点位" in text


def test_not_found_and_empty() -> None:
    assert "没找到" in starsea_reply.not_found_text("恐龙", ["迷途小屋之屿"])
    assert "还没有数据" in starsea_reply.empty_text()


async def test_reply_map_list(fake_client) -> None:
    reply = await starsea_reply.reply_map("", make_env(fake_client))
    assert "禾夏H83区" in reply


async def test_reply_point_no_arg_lists_regions(fake_client) -> None:
    reply = await starsea_reply.reply_point("", make_env(fake_client))
    assert "个区域" in reply
    assert "禾夏H83区" in reply


async def test_reply_point_detail(fake_client) -> None:
    reply = await starsea_reply.reply_point("迷途小屋之屿", make_env(fake_client))
    assert "【迷途小屋之屿】" in reply


async def test_reply_search_species(fake_client) -> None:
    reply = await starsea_reply.reply_search("黑紫蛱蝶", make_env(fake_client))
    assert "出现在 1 个点位" in reply


async def test_reply_smart_routing(fake_client) -> None:
    env = make_env(fake_client)
    assert "【禾夏H83区】" in await starsea_reply.reply_smart("H83", env)
    assert "【迷途小屋之屿】" in await starsea_reply.reply_smart("点位 迷途小屋之屿", env)
    assert "没找到" in await starsea_reply.reply_smart("完全不存在的词汇", env)


async def test_reply_map_image(fake_client, starsea_data) -> None:
    import io

    from PIL import Image

    from nonebot_plugin_bugu.config import Config as Cfg
    from nonebot_plugin_bugu.features.common import ReplyEnv
    from nonebot_plugin_bugu.features.starsea import reply as reply_mod
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")

    sea_map = starsea_data.maps[0]
    buffer = io.BytesIO()
    Image.new("RGBA", (400, 225), (20, 40, 80, 255)).save(buffer, format="PNG")
    fake_client.images = {sea_map.image: buffer.getvalue()}

    env = ReplyEnv(client=fake_client, config=Cfg(), fonts=fonts)
    reply = await reply_mod.reply_map("H83", env)
    assert isinstance(reply, bytes)
    assert reply.startswith(PNG_MAGIC)


def test_catalog_pool(starsea_data) -> None:
    pool = starsea_reply.catalog_pool(starsea_data, "昆虫")
    assert pool and all(sp.kind_name == "昆虫" for sp in pool)
    assert starsea_reply.catalog_pool(starsea_data, "鱼") == []


def test_species_catalog_text_kinds(starsea_data) -> None:
    text = starsea_reply.species_catalog_text(starsea_data, "")
    assert "星海图鉴" in text
    assert "昆虫" in text


def test_species_catalog_text_pages(starsea_data) -> None:
    text = starsea_reply.species_catalog_text(starsea_data, "昆虫", page=1, per_page=1)
    assert "第 1/2 页" in text
    assert "星海 列表 昆虫 2" in text


async def test_reply_catalog_kind_index(fake_client, starsea_data) -> None:
    import io

    from PIL import Image

    from nonebot_plugin_bugu.config import Config as Cfg
    from nonebot_plugin_bugu.features.common import ReplyEnv
    from nonebot_plugin_bugu.features.starsea import reply as reply_mod
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")

    buffer = io.BytesIO()
    Image.new("RGBA", (80, 80), (120, 160, 90, 255)).save(buffer, format="PNG")
    fake_client.images = {sp.icon: buffer.getvalue() for sp in starsea_data.species.values()}

    env = ReplyEnv(client=fake_client, config=Cfg(), fonts=fonts)
    reply = await reply_mod.reply_catalog("", env)
    assert isinstance(reply, bytes)
    assert reply.startswith(PNG_MAGIC)


async def test_reply_catalog_species(fake_client, starsea_data) -> None:
    import io

    from PIL import Image

    from nonebot_plugin_bugu.config import Config as Cfg
    from nonebot_plugin_bugu.features.common import ReplyEnv
    from nonebot_plugin_bugu.features.starsea import reply as reply_mod
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")

    buffer = io.BytesIO()
    Image.new("RGBA", (80, 80), (120, 160, 90, 255)).save(buffer, format="PNG")
    fake_client.images = {sp.icon: buffer.getvalue() for sp in starsea_data.species.values()}

    env = ReplyEnv(client=fake_client, config=Cfg(), fonts=fonts)
    reply = await reply_mod.reply_catalog("昆虫 1", env)
    assert isinstance(reply, bytes)
    assert reply.startswith(PNG_MAGIC)


async def test_reply_point_by_region(fake_client) -> None:
    reply = await starsea_reply.reply_point("H83", make_env(fake_client))
    assert "迷途小屋之屿" in reply
    assert "3 个点位" in reply
