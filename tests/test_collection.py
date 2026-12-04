from nonebot_plugin_bugu.collection import (
    KIND_FLOWER,
    KIND_RECIPE,
    KIND_STARSEA,
    CollectionStore,
)
from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features import collection as collection_reply
from nonebot_plugin_bugu.features.common import ReplyEnv


def make_env(fake_client, store=None, user_id="100") -> ReplyEnv:
    return ReplyEnv(
        client=fake_client,
        config=Config(bugu_image_enabled=False),
        fonts=None,
        user_id=user_id,
        store=store or CollectionStore(None),
    )


# ------------------------------------------------------------------ 存储


async def test_store_toggle_and_query() -> None:
    store = CollectionStore(None)
    await store.ensure_loaded()
    assert store.has("1", KIND_STARSEA, 5) is False
    assert await store.toggle("1", KIND_STARSEA, 5) is True
    assert store.has("1", KIND_STARSEA, 5) is True
    assert store.stats("1") == {KIND_STARSEA: 1, KIND_FLOWER: 0, KIND_RECIPE: 0}
    assert await store.toggle("1", KIND_STARSEA, 5) is False
    assert store.has("1", KIND_STARSEA, 5) is False


async def test_store_isolated_between_users() -> None:
    store = CollectionStore(None)
    await store.ensure_loaded()
    await store.toggle("1", KIND_FLOWER, "黄百合")
    assert store.has("1", KIND_FLOWER, "黄百合") is True
    assert store.has("2", KIND_FLOWER, "黄百合") is False


async def test_store_persists(tmp_path) -> None:
    path = tmp_path / "collection.json"
    store = CollectionStore(path)
    await store.ensure_loaded()
    await store.toggle("42", KIND_RECIPE, 1)
    await store.toggle("42", KIND_STARSEA, 7)
    assert path.is_file()

    reloaded = CollectionStore(path)
    await reloaded.ensure_loaded()
    assert reloaded.has("42", KIND_RECIPE, 1) is True
    assert reloaded.has("42", KIND_STARSEA, 7) is True
    assert reloaded.total("42") == 2


async def test_store_clear(tmp_path) -> None:
    store = CollectionStore(tmp_path / "c.json")
    await store.ensure_loaded()
    await store.toggle("1", KIND_FLOWER, "黄百合")
    await store.toggle("1", KIND_RECIPE, 3)
    assert await store.clear("1", KIND_FLOWER) == 1
    assert await store.clear("1") == 1
    assert store.total("1") == 0


async def test_store_tolerates_broken_file(tmp_path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("not json", encoding="utf-8")
    store = CollectionStore(path)
    await store.ensure_loaded()
    assert store.total("1") == 0


# ------------------------------------------------------------------ 命令


async def test_overview(fake_client) -> None:
    reply = await collection_reply.reply_collection("", make_env(fake_client))
    assert "星海物种：0 / 9" in reply
    assert "鲜花：0 / 14" in reply
    assert "菜谱：0 / 10" in reply


async def test_toggle_species(fake_client) -> None:
    env = make_env(fake_client)
    reply = await collection_reply.reply_collection("疆星步甲", env)
    assert "已标记收集" in reply
    assert "1 / 9" in reply

    reply = await collection_reply.reply_collection("疆星步甲", env)
    assert "已取消收集" in reply


async def test_toggle_flower(fake_client) -> None:
    env = make_env(fake_client)
    reply = await collection_reply.reply_collection("黄百合", env)
    assert "鲜花" in reply
    assert "已标记收集" in reply
    assert "1 / 14" in reply


async def test_toggle_recipe(fake_client) -> None:
    env = make_env(fake_client)
    reply = await collection_reply.reply_collection("炒鲜蔬", env)
    assert "菜谱" in reply
    assert "1 / 10" in reply


async def test_ambiguous_name(fake_client) -> None:
    reply = await collection_reply.reply_collection("紫罗兰", make_env(fake_client))
    assert "多个图鉴" in reply
    assert "收藏 星海 紫罗兰" in reply
    assert "收藏 鲜花 紫罗兰" in reply


async def test_hint_disambiguates(fake_client) -> None:
    env = make_env(fake_client)
    reply = await collection_reply.reply_collection("鲜花 紫罗兰", env)
    assert "鲜花" in reply
    assert "已标记收集" in reply


async def test_not_found(fake_client) -> None:
    reply = await collection_reply.reply_collection("不存在的东西", make_env(fake_client))
    assert "没找到" in reply


async def test_starsea_progress(fake_client) -> None:
    env = make_env(fake_client)
    await collection_reply.reply_collection("疆星步甲", env)
    reply = await collection_reply.reply_collection("星海", env)
    assert "星海收集进度：1 / 9" in reply
    assert "迷途小屋之屿 1/9" in reply


async def test_flower_progress(fake_client) -> None:
    env = make_env(fake_client)
    await collection_reply.reply_collection("黄百合", env)
    reply = await collection_reply.reply_collection("鲜花", env)
    assert "鲜花收集进度：1 / 14" in reply
    assert "百合 1/6" in reply


async def test_recipe_progress(fake_client) -> None:
    env = make_env(fake_client)
    await collection_reply.reply_collection("炒鲜蔬", env)
    reply = await collection_reply.reply_collection("菜谱", env)
    assert "菜谱收集进度：1 / 10" in reply
    assert "简单" in reply


async def test_clear(fake_client) -> None:
    env = make_env(fake_client)
    await collection_reply.reply_collection("疆星步甲", env)
    reply = await collection_reply.reply_collection("清空", env)
    assert "已清空" in reply
    assert env.store.total(env.user_id) == 0
