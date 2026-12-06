import httpx

from nonebot_plugin_bugu.api import BuguClient
from nonebot_plugin_bugu.config import DEFAULT_API_BASE
from nonebot_plugin_bugu.features.flowers.data import parse_flowers
from nonebot_plugin_bugu.features.flowers.reply import flower_text
from nonebot_plugin_bugu.features.neighbors.data import parse_neighbors
from nonebot_plugin_bugu.features.neighbors.reply import entries_text
from nonebot_plugin_bugu.features.recipes.catalog import AUDITED_VERSION, EDITION_ANCHORS
from nonebot_plugin_bugu.features.recipes.data import parse_recipes
from nonebot_plugin_bugu.features.recipes.reply import recipe_text, stats_text
from nonebot_plugin_bugu.features.recipes.search import search
from nonebot_plugin_bugu.features.starsea.data import parse_starsea
from nonebot_plugin_bugu.features.starsea.search import find_points, search_points


def _public_recipes():
    return {
        "set": "beta",
        "version": AUDITED_VERSION,
        "recipes": [
            {"number": number, "name": EDITION_ANCHORS.get(number), "incomplete": True}
            for number in range(1, 158)
        ],
    }


async def test_public_recipe_lookup_uses_supplement():
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/bootstrap"
        assert request.url.params["set"] == "beta"
        return httpx.Response(200, json=_public_recipes())

    client = BuguClient(api_base=DEFAULT_API_BASE, transport=httpx.MockTransport(respond))
    try:
        book = await client.get_recipes(force=True)
    finally:
        await client.aclose()

    pudding = book.by_number(64)
    assert pudding is not None
    assert pudding.name == "烤米布丁"
    assert [slot.label for slot in pudding.ingredients] == ["稻米", "奶"]
    assert "6次" in recipe_text(book, pudding)
    assert any(hit.recipe == pudding for hit in search(book, "烤箱 牛奶")[0])
    assert book.by_number(1).buff.effect_raw == "4次"
    assert book.by_number(77).kitchen is None
    assert "待游戏内复核" in recipe_text(book, book.by_number(77))
    assert "151 道" in stats_text(book)
    assert not book.by_number(153).name


def test_recipe_supplement_respects_updates_and_test_edition():
    payload = _public_recipes()
    payload["version"] = "beta:new"
    payload["recipes"][63].update(name="烤米布丁", strength=42)
    book = parse_recipes(payload, DEFAULT_API_BASE)
    assert book.by_number(64).strength == 42
    assert book.by_number(26).name == "菠香煨鱼串"

    payload["set"] = "test"
    assert not parse_recipes(payload, DEFAULT_API_BASE).by_number(26).name


def test_public_islet_aliases_and_harvest():
    data = parse_starsea({
        "maps": [{
            "code": "H83",
            "points": [
                {"name": "灰矿屿", "trees": ["苹果树"], "speciesIds": [1]},
                {"name": "竹夜屿", "trees": ["竹子"]},
            ],
        }],
        "species": [
            {"id": 1, "name": "苹果树", "kind": "树木"},
            {"id": 2, "name": "李树", "kind": "树木"},
        ],
    }, DEFAULT_API_BASE)
    [(_, mine)] = find_points(data, "H83 灰矿之屿")
    assert mine.name == "灰矿屿"
    assert [species.name for species in data.species_of(mine)] == ["李树"]
    [hit] = search_points(data, "竹笋")
    assert hit.point.name == "竹夜屿"
    assert hit.matched == ["竹笋"]


def test_public_neighbor_profiles_mark_test_data(neighbors_payload):
    book = parse_neighbors(neighbors_payload, DEFAULT_API_BASE)
    frostia = book.find("幻雪")
    assert frostia is not None
    assert "连接测试档案" in entries_text(frostia, "likes")
    assert "琉璃水果派" in entries_text(frostia, "likes")
    assert book.find("纳蕾娜") is not None


def test_petunia_details_keep_unverified_fields_open(flowers_payload):
    book = parse_flowers(flowers_payload, DEFAULT_API_BASE)
    assert len(book.flowers_of("矮牵牛")) == 6
    flower = book.find_flower("浅蓝矮牵牛")
    assert flower is not None
    assert flower.color == "蓝色"
    assert not flower.grade
    assert "待核实" in flower_text(book, flower)
