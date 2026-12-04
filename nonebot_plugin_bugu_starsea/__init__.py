"""星布谷地 · 星海地图（布谷工具箱）NoneBot2 插件。"""

from nonebot import require
from nonebot.plugin import PluginMetadata

from .config import Config

__plugin_meta__ = PluginMetadata(
    name="星海地图",
    description=(
        "查询星布谷地「星海地图」：区域底图与点位编号、点位可采集物、"
        "物种出现在哪些点位，数据来自布谷工具箱"
    ),
    usage=(
        "/星海地图 [区域] —— 区域地图卡片，不填则列出所有区域\n"
        "/星海点位 <点位名> —— 点位详情卡片\n"
        "/星海查 <关键词> —— 按物种 / 大类 / 点位名跨区域搜索\n"
        "/星海 <任意词> —— 智能识别区域 / 点位 / 物种\n"
        "/星海刷新 —— 超管：强制刷新数据并清空图片缓存"
    ),
    type="application",
    homepage="https://github.com/TonyLiangP2010405/nonebot-plugin-bugu-starsea",
    config=Config,
    supported_adapters={"~onebot.v11"},
)

require("nonebot_plugin_localstore")

from . import commands as commands  # noqa: E402,F401
