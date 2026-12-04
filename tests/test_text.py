def test_help_text() -> None:
    from nonebot_plugin_bugu_starsea.text import help_text

    text = help_text("/")
    assert "/星海地图" in text
    assert "/星海点位" in text
    assert "/星海查" in text
    assert "数据来源" in text


def test_help_text_custom_prefix() -> None:
    from nonebot_plugin_bugu_starsea.text import help_text

    assert "!星海地图" in help_text("!")


def test_map_list_text(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.text import map_list_text

    text = map_list_text(starsea_data)
    assert "1 个区域" in text
    assert "禾夏H83区" in text
    assert "H83" in text


def test_map_text(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.text import map_text

    text = map_text(starsea_data, starsea_data.maps[0])
    assert "【禾夏H83区】" in text
    assert "迷途小屋之屿" in text
    assert "9 种" in text
    assert "本区可初次偶遇" in text


def test_point_text(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.text import point_text

    sea_map = starsea_data.maps[0]
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    text = point_text(starsea_data, sea_map, point)
    assert "【迷途小屋之屿】昆虫" in text
    assert "9 种可采集物" in text
    assert "昆虫 2" in text
    assert "疆星步甲(S)" in text
    assert "黑紫蛱蝶(S·特产)" in text
    assert "树木 2" in text


def test_point_text_station(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.text import point_text

    sea_map = starsea_data.maps[0]
    station = next(p for p in sea_map.points if p.name == "禾夏H83区")
    text = point_text(starsea_data, sea_map, station)
    assert "传送点" in text
    assert "伊佐奇" in text


def test_point_text_special(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.text import point_text

    sea_map = starsea_data.maps[0]
    door = next(p for p in sea_map.points if p.type == "StarDoor")
    text = point_text(starsea_data, sea_map, door)
    assert "星门" in text
    assert "通往其他星球的门" in text


def test_search_text(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.search import search_points
    from nonebot_plugin_bugu_starsea.text import search_text

    hits = search_points(starsea_data, "昆虫")
    text = search_text(starsea_data, hits, "昆虫", limit=12)
    assert "搜索「昆虫」" in text
    assert "命中 1 个点位" in text
    assert "迷途小屋之屿" in text


def test_search_text_limited(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.search import PointHit, search_points
    from nonebot_plugin_bugu_starsea.text import search_text

    hit = search_points(starsea_data, "昆虫")[0]
    hits = [hit, hit, hit]
    text = search_text(starsea_data, hits, "昆虫", limit=2)
    assert "只显示前 2 个" in text
    assert isinstance(hit, PointHit)


def test_species_text(starsea_data) -> None:
    from nonebot_plugin_bugu_starsea.text import species_text

    species = next(sp for sp in starsea_data.species.values() if sp.name == "黑紫蛱蝶")
    text = species_text(starsea_data, species)
    assert "黑紫蛱蝶" in text
    assert "金色品质" in text
    assert "星屿特产" in text
    assert "迷途小屋之屿" in text


def test_not_found_text() -> None:
    from nonebot_plugin_bugu_starsea.text import not_found_text

    text = not_found_text("恐龙", ["迷途小屋之屿"])
    assert "没找到" in text
    assert "迷途小屋之屿" in text


def test_empty_text() -> None:
    from nonebot_plugin_bugu_starsea.text import empty_text

    assert "还没有数据" in empty_text()
