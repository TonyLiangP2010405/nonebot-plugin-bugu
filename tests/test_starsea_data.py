from nonebot_plugin_bugu.values import grade_text


def test_parse_basic(starsea_data) -> None:
    data = starsea_data
    assert [m.code for m in data.maps] == ["H83"]
    assert data.point_count == 3
    assert len(data.species) == 9
    assert data.maps[0].display_name == "禾夏H83区"


def test_absolute_urls(starsea_data) -> None:
    data = starsea_data
    sea_map = data.maps[0]
    assert sea_map.image.startswith("https://example.test/media/")
    point = next(p for p in sea_map.points if p.name == "迷途小屋之屿")
    assert point.header.startswith("https://example.test/media/")
    species = data.species_of(point)[0]
    assert species.icon.startswith("https://example.test/media/")


def test_species_of_keeps_api_order(starsea_data) -> None:
    data = starsea_data
    point = next(p for p in data.maps[0].points if p.name == "迷途小屋之屿")
    names = [sp.name for sp in data.species_of(point)]
    assert names[0] == "疆星步甲"
    # 顺序完全按接口给的 speciesIds：昆虫 → 树木 → 鲜花 → 创想卡 → 种子
    assert [sp.kind for sp in data.species_of(point)][:5] == [
        "昆虫",
        "昆虫",
        "树木",
        "树木",
        "鲜花",
    ]


def test_groups_of(starsea_data) -> None:
    data = starsea_data
    point = next(p for p in data.maps[0].points if p.name == "迷途小屋之屿")
    groups = data.groups_of(point)
    assert [name for name, _ in groups] == ["昆虫", "树木", "鲜花", "创想卡", "种子"]
    assert sum(len(lst) for _, lst in groups) == len(point.species_ids)


def test_flower_fields(starsea_data) -> None:
    data = starsea_data
    species = next(sp for sp in data.species.values() if sp.name == "紫罗兰")
    assert species.flower_family == "紫罗兰"
    assert species.flower_state is not None
    assert species.flower_state_name
    assert species.islet_specialty is True


def test_special_points(starsea_data) -> None:
    data = starsea_data
    sea_map = data.maps[0]
    station = next(p for p in sea_map.points if p.name == "禾夏H83区")
    assert station.is_station is True
    assert station.special is True
    assert sea_map.encounters and sea_map.encounters[0].name == "伊佐奇"
    door = next(p for p in sea_map.points if p.type == "StarDoor")
    assert door.special is True
    assert door.note == "通往其他星球的门"


def test_points_with_species(starsea_data) -> None:
    data = starsea_data
    species = next(sp for sp in data.species.values() if sp.name == "黑紫蛱蝶")
    places = data.points_with_species(species.id)
    assert [p.name for _, p in places] == ["迷途小屋之屿"]


def test_ordered_points(starsea_data) -> None:
    names = [p.name for p in starsea_data.maps[0].ordered_points()]
    assert names == ["由此前往塔法T31区", "迷途小屋之屿", "禾夏H83区"]


def test_find_map(starsea_data) -> None:
    data = starsea_data
    assert data.find_map("h83") is not None
    assert data.find_map("H84") is None


def test_grade_text() -> None:
    assert grade_text("S") == "金色"
    assert grade_text("a") == "紫色"
    assert grade_text("") == "未知"
    assert grade_text("Z") == "未知"
