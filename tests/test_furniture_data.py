import pytest

from nonebot_plugin_bugu.features.furniture.data import parse_furniture
from nonebot_plugin_bugu.features.furniture.search import search

BASE = "https://example.test"


def test_parse_furniture_preserves_stable_fields_and_blank_values(furniture_payload) -> None:
    book = parse_furniture(furniture_payload, BASE)

    assert book.count == 3
    sofa = book.by_id(780)
    assert sofa.name == "花叶拼布沙发"
    assert sofa.sub_type == "座椅"
    assert sofa.series_name == "花叶拼布"
    assert sofa.colors == ["橙色", "黄色"]
    assert sofa.materials == ["布艺"]
    assert sofa.icon == f"{BASE}/img/furniture/780.webp"

    worktable = book.find_exact("33")
    assert worktable.description == ""
    assert worktable.colors == []
    assert worktable.materials == []
    assert book.find_exact("花叶拼布沙发") is sofa
    assert book.find_exact("拼布沙发") is None


def test_filter_options_count_individual_materials_and_colors(furniture_book) -> None:
    options = furniture_book.filter_options()

    assert [(item.value, item.count) for item in options["category"]] == [("其他", 2), ("起居", 1)]
    assert ("木制", 1) in [(item.value, item.count) for item in options["material"]]
    assert ("橙色", 1) in [(item.value, item.count) for item in options["color"]]
    assert [(item.value, item.count) for item in options["subType"]] == [("制作台", 2), ("座椅", 1)]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ["手工图桌", "花叶拼布沙发", "烹饪台"]),
        ("沙发", ["花叶拼布沙发"]),
        ("花叶拼布", ["花叶拼布沙发"]),
        ("起居 蓝色", ["花叶拼布沙发"]),
        ("木制", ["手工图桌"]),
        ("橙色", ["花叶拼布沙发"]),
        ("制作台", ["手工图桌", "烹饪台"]),
        ("格连商店", ["花叶拼布沙发"]),
        ("白色 起居", []),
        ("不存在的家具", []),
    ],
)
def test_search_combines_name_filters_and_composite_fields(
    furniture_book, query: str, expected: list[str]
) -> None:
    assert [item.name for item in search(furniture_book, query)] == expected


@pytest.mark.parametrize("payload", [None, [], {}, {"furniture": []}, {"furniture": "bad"}])
def test_parse_furniture_rejects_missing_or_empty_catalog(payload) -> None:
    with pytest.raises(ValueError):
        parse_furniture(payload, BASE)
