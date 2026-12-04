import sys

import nonebot


def test_plugin_load() -> None:
    # 其他单元测试可能已经导入过包；NoneBot 要求插件由插件管理器首次导入。
    for module_name in [
        name
        for name in sys.modules
        if name == "nonebot_plugin_bugu_starsea" or name.startswith("nonebot_plugin_bugu_starsea.")
    ]:
        sys.modules.pop(module_name)
    plugin = nonebot.load_plugin("nonebot_plugin_bugu_starsea")
    assert plugin is not None
    assert plugin.metadata is not None
    assert plugin.metadata.name == "星海地图"
    assert plugin.metadata.supported_adapters == {"~onebot.v11"}
    assert "星海地图" in (plugin.metadata.usage or "")
