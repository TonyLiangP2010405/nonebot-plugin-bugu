import pytest

from nonebot_plugin_bugu.features.starsea.search import (
    PointHit,
    find_maps,
    find_points,
    find_species,
    fold,
    match_kinds,
    resolve_query,
    search_points,
    split_region_prefix,
    suggest,
)


def test_fold_and_split() -> None:
    assert fold("  禾夏 H83 ") == "禾夏h83"
    assert split_region_prefix("H83 迷途小屋之屿") == ("H83", "迷途小屋之屿")
    assert split_region_prefix("迷途小屋之屿") == ("", "迷途小屋之屿")


def test_find_maps(starsea_data) -> None:
    assert [m.code for m in find_maps(starsea_data, "H83")] == ["H83"]
    assert [m.code for m in find_maps(starsea_data, "h83")] == ["H83"]
    assert [m.code for m in find_maps(starsea_data, "禾夏")] == ["H83"]
    assert find_maps(starsea_data, "T31") == []
    assert find_maps(starsea_data, "") == []


def test_find_points(starsea_data) -> None:
    exact = find_points(starsea_data, "迷途小屋之屿")
    assert len(exact) == 1 and exact[0][1].name == "迷途小屋之屿"

    partial = find_points(starsea_data, "迷途")
    assert [p.name for _, p in partial] == ["迷途小屋之屿"]

    scoped = find_points(starsea_data, "H83 迷途")
    assert [p.name for _, p in scoped] == ["迷途小屋之屿"]

    assert find_points(starsea_data, "H84 迷途") == []
    assert find_points(starsea_data, "") == []


def test_find_points_fuzzy(starsea_data) -> None:
    # 手滑打成「迷途小屋之屿」也能找到
    fuzzy = find_points(starsea_data, "迷途小屋之屿")
    assert [p.name for _, p in fuzzy] == ["迷途小屋之屿"]


def test_find_species(starsea_data) -> None:
    exact = find_species(starsea_data, "黑紫蛱蝶")
    assert len(exact) == 1
    # 精确命中优先，只回一个
    assert [sp.name for sp in find_species(starsea_data, "紫罗兰")] == ["紫罗兰"]
    # 包含匹配能捞出一整个色系
    contains = find_species(starsea_data, "罗兰")
    assert len(contains) == 3
    assert find_species(starsea_data, "河鱼") == []


def test_match_kinds(starsea_data) -> None:
    assert match_kinds(starsea_data, "鱼") == {"河鱼", "海鱼"}
    assert match_kinds(starsea_data, "生物") == {"昆虫", "河鱼", "海鱼", "海岸生物"}
    assert match_kinds(starsea_data, "树") == {"树木"}
    assert match_kinds(starsea_data, "昆虫") == {"昆虫"}
    assert match_kinds(starsea_data, "") == set()


def test_search_points_by_species(starsea_data) -> None:
    hits = search_points(starsea_data, "苹果树")
    assert len(hits) == 1
    hit = hits[0]
    assert isinstance(hit, PointHit)
    assert hit.point.name == "迷途小屋之屿"
    assert "苹果树" in hit.matched
    assert hit.name_hit is False


def test_search_points_by_kind(starsea_data) -> None:
    hits = search_points(starsea_data, "昆虫")
    assert [h.point.name for h in hits] == ["迷途小屋之屿"]
    hits = search_points(starsea_data, "生物")
    assert [h.point.name for h in hits] == ["迷途小屋之屿"]


def test_search_points_by_name(starsea_data) -> None:
    hits = search_points(starsea_data, "禾夏")
    assert len(hits) == 1
    assert hits[0].name_hit is True
    assert hits[0].matched == []


def test_search_points_nothing(starsea_data) -> None:
    assert search_points(starsea_data, "不存在的物种") == []
    assert search_points(starsea_data, "") == []


def test_search_points_limit(starsea_data) -> None:
    hits = search_points(starsea_data, "昆虫", limit=0)
    assert len(hits) == 1
    assert search_points(starsea_data, "昆虫", limit=1) == hits


@pytest.mark.parametrize(
    ("query", "kind"),
    [
        ("禾夏", "map"),
        ("H83", "map"),
        ("迷途小屋之屿", "point"),
        ("黑紫蛱蝶", "species"),
        ("苹果", "search"),
        ("完全不存在的东西", "none"),
    ],
)
def test_resolve_query(starsea_data, query: str, kind: str) -> None:
    assert resolve_query(starsea_data, query).kind == kind


def test_resolve_query_empty(starsea_data) -> None:
    assert resolve_query(starsea_data, "").kind == "none"


def test_suggest(starsea_data) -> None:
    suggestions = suggest(starsea_data, "迷途小屋之屿")
    assert "迷途小屋之屿" in suggestions
