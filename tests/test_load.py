import sys

import nonebot


def test_plugin_load() -> None:
    # 其他单元测试可能已经导入过包；NoneBot 要求插件由插件管理器首次导入。
    for module_name in [
        name
        for name in sys.modules
        if name == "nonebot_plugin_bugu" or name.startswith("nonebot_plugin_bugu.")
    ]:
        sys.modules.pop(module_name)
    plugin = nonebot.load_plugin("nonebot_plugin_bugu")
    assert plugin is not None
    assert plugin.metadata is not None
    assert plugin.metadata.name == "布谷工具箱"
    assert plugin.metadata.supported_adapters == {"~onebot.v11"}
    assert "/菜谱" in (plugin.metadata.usage or "")
    assert "/星海" in (plugin.metadata.usage or "")


def test_commands_registered() -> None:
    from nonebot_plugin_bugu import commands

    for matcher in (
        commands.bugu,
        commands.starsea,
        commands.starsea_map,
        commands.starsea_point,
        commands.starsea_search,
        commands.recipe,
        commands.recipe_search,
        commands.neighbor,
        commands.flower,
        commands.collection,
        commands.refresh,
    ):
        assert matcher is not None


def test_help_text() -> None:
    from nonebot_plugin_bugu.commands import help_text

    text = help_text()
    assert "布谷工具箱" in text
    assert "/菜谱" in text
    assert "/星海" in text
    assert "/友邻" in text
    assert "/鲜花" in text
    assert "/收藏" in text
