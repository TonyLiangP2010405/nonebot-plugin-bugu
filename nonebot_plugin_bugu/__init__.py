"""布谷工具箱（星布谷地小助手）NoneBot2 插件。"""

from nonebot import require
from nonebot.plugin import PluginMetadata

from .config import Config

__plugin_meta__ = PluginMetadata(
    name="布谷工具箱",
    description=(
        "星布谷地小助手：菜谱查询、星海地图、友邻备忘、鲜花培育、家具图鉴。"
        "随包图鉴与图片可离线使用，星光小站提供在线社区功能"
    ),
    usage=(
        "/布谷 —— 查看全部指令\n"
        "/菜谱 <菜名 / 编号> —— 菜谱卡片；/菜谱查 <食材 / 类型 / 厨具> 搜索\n"
        "/星海 <词> —— 星海智能查询；/星海地图 / /星海点位 / /星海查\n"
        "/友邻 [名字] [喜爱/好感/反感/关于] —— 友邻档案\n"
        "/鲜花 [品种 / 花名] —— 培育配方与花色\n"
        "/家具 [名称 / 编号] —— 家具详情；/家具 列表 / /家具查 搜索筛选\n"
        "/星光 —— 星光小站菜价、商店、互助、组队、分享与订阅\n"
        "/布谷刷新 —— 超管：刷新数据并清空图片缓存"
    ),
    type="application",
    homepage="https://github.com/TonyLiangP2010405/nonebot-plugin-bugu",
    config=Config,
    supported_adapters={"~onebot.v11"},
)

require("nonebot_plugin_localstore")

from . import commands as commands  # noqa: E402,F401
from .features.starlight import commands as starlight_commands  # noqa: E402,F401
from .warmup import setup as setup_warmup  # noqa: E402

# 后台定时预热（常开）：启动先刷一遍，之后按缓存 TTL 的一半循环刷新
setup_warmup()
