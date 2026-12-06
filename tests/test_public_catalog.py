from nonebot_plugin_bugu.config import DEFAULT_API_BASE
from nonebot_plugin_bugu.features.flowers.data import parse_flowers
from nonebot_plugin_bugu.features.neighbors.data import parse_neighbors
from nonebot_plugin_bugu.features.recipes.data import parse_recipes
from nonebot_plugin_bugu.features.starsea.data import parse_starsea
from nonebot_plugin_bugu.features.starsea.search import find_points, search_points


def test_recipe_parser_does_not_apply_legacy_supplement() -> None:
    payload = {
        "set": "beta",
        "version": "beta:157:347531671494",
        "recipes": [
            {"number": 1, "name": "炒鲜蔬"},
            {"number": 26, "nameSpecified": False},
            {"number": 39, "name": "时鱼汤"},
            {"number": 64, "name": "烤米布丁", "strength": 42},
            {"number": 76, "name": "和煦花果茶"},
            {"number": 143, "name": "乡蔬小麦面"},
        ],
    }
    book = parse_recipes(payload, DEFAULT_API_BASE)
    assert book.by_number(64).strength == 42
    assert book.by_number(26).name == ""
    assert book.by_number(64).name == "烤米布丁"


def test_starsea_parser_uses_supplied_aliases_without_rewriting_species() -> None:
    data = parse_starsea({
        "maps": [{
            "code": "H83",
            "points": [
                {
                    "name": "灰矿屿",
                    "aliases": ["灰矿之屿"],
                    "trees": ["苹果树"],
                    "speciesIds": [1],
                },
                {"name": "竹夜之屿", "aliases": ["竹夜屿"], "trees": ["竹子"]},
            ],
        }],
        "species": [
            {"id": 1, "name": "苹果树", "kind": "树木"},
            {"id": 2, "name": "李树", "kind": "树木"},
        ],
    }, DEFAULT_API_BASE)
    [(_, mine)] = find_points(data, "H83 灰矿之屿")
    assert mine.name == "灰矿屿"
    assert [species.name for species in data.species_of(mine)] == ["苹果树"]
    [hit] = search_points(data, "竹笋")
    assert hit.point.name == "竹夜之屿"
    assert hit.matched == ["竹笋"]


def test_neighbor_parser_does_not_inject_connection_test_profiles(neighbors_payload) -> None:
    book = parse_neighbors(neighbors_payload, DEFAULT_API_BASE)
    assert book.find("幻雪") is None
    assert book.find("纳蕾娜") is None


def test_flower_parser_does_not_inject_petunias_into_custom_sources(flowers_payload) -> None:
    book = parse_flowers(flowers_payload, DEFAULT_API_BASE)
    assert book.flowers_of("矮牵牛") == []
