# nonebot-plugin-bugu

[![PyPI](https://img.shields.io/pypi/v/nonebot-plugin-bugu)](https://pypi.org/project/nonebot-plugin-bugu/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)
[![NoneBot2](https://img.shields.io/badge/NoneBot2-2.2%2B-5B8FF9)](https://nonebot.dev)

星布谷地小助手 —— 菜谱、星海、友邻、鲜花、家具五类图鉴。默认随包附带核对后的数据和图片，断网也能查询与出图：

| 模块 | 能干什么 |
| --- | --- |
| 🍳 **菜谱查询** | 公测 1.0 菜谱，支持按编号、名称、食材、厨具和效果查询，也可按目录翻页 |
| 🗺 **星海地图** | 区域地图、点位详情和物种图鉴；支持常见岛名别称，也能反查可能出现的点位和采集产物 |
| 🧑‍🤝‍🧑 **友邻备忘** | 10 位公测友邻的档案、送礼偏好、好感和能力 |
| 🌷 **鲜花培育** | 14 个品种、93 种花色，提供已有的亲本配方和获取途径 |
| 🪑 **家具图鉴** | 公测 1.0 共 953 件家具，支持名称、编号、分类、品质、套组、材质和颜色查询 |

![区域地图](docs/map-card.png)

![点位详情](docs/point-card.png)

![菜谱卡片](docs/recipe-card.png)

![友邻档案](docs/neighbor-card.png)

![鲜花培育](docs/flower-card.png)

![家具详情](docs/furniture-card.png)

不知道菜名 / 物种名也能查——目录是图片，用页码翻：

![菜谱目录](docs/recipe-catalog.png)

![星海图鉴](docs/starsea-catalog.png)

![家具目录](docs/furniture-catalog.png)

## 安装

需要 Python 3.9+ 和 NoneBot2（OneBot V11 适配器）。

```bash
nb plugin install nonebot-plugin-bugu   # nb-cli
pip install nonebot-plugin-bugu         # pip
poetry add nonebot-plugin-bugu          # poetry
```

也可以直接从源码装：

```bash
pip install git+https://github.com/TonyLiangP2010405/nonebot-plugin-bugu
```

加载方式：

```python
import nonebot
from nonebot.adapters.onebot.v11 import Adapter

nonebot.init()
driver = nonebot.get_driver()
driver.register_adapter(Adapter)
nonebot.load_builtin_plugins()
nonebot.load_plugin("nonebot_plugin_bugu")
```

## 配置

配置项写在 NoneBot 项目的 `.env` 里，全部有默认值，**不配也能直接用**。升级时如果仍配置着旧地址 `https://bugu.nsun200512.cc`，会自动迁移到随包模式，无需手动删除。

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `BUGU_API_BASE` | `https://www.bugubook.cn` | 自定义兼容接口地址；默认值使用随包图鉴，不建议修改 |
| `BUGU_REQUEST_TIMEOUT` | `15.0` | 自定义接口的单次请求超时（秒） |
| `BUGU_DATA_CACHE_TTL` | `21600` | 自定义接口的数据缓存时长（秒）；后台刷新间隔 = 它的一半（最低 30 分钟） |
| `BUGU_IMAGE_CACHE_TTL` | `2592000` | 底图 / 图标 / 立绘磁盘缓存时长（秒） |
| `BUGU_IMAGE_ENABLED` | `true` | 是否出图；关闭后只发文字 |
| `BUGU_COOLDOWN_SECONDS` | `3` | 同一用户两次出图的最小间隔（秒），`0` 不限制 |
| `BUGU_SEARCH_LIMIT` | `12` | 一次搜索最多列多少条 |
| `BUGU_FONT_PATH` | `（空）` | 中文字体路径，留空自动探测系统字体 |
| `BUGU_FONT_INDEX` | `0` | 字体索引（`.ttc` 集合文件用） |
| `BUGU_BOLD_FONT_PATH` | `（空）` | 粗体字体路径，留空用常规体加描边模拟 |
| `BUGU_BOLD_FONT_INDEX` | `0` | 粗体字体索引 |

### 关于字体

渲染中文需要中文字体，插件会按顺序自动探测：

- **macOS**：`Hiragino Sans GB` → `PingFang SC` → `STHeiti` → `Songti SC` → `Arial Unicode MS`
- **Linux**：`Noto Sans CJK` → `WenQuanYi Zen Hei / Micro Hei` → `AR PL UMing`
- **Windows**：`Microsoft YaHei` → `SimHei` → `SimSun`

探测不到就用 `BUGU_FONT_PATH` 指定；连字体都没有时会自动改发文字版，不会报错。

## 使用方法

命令前缀跟随 NoneBot 的 `command_start`（默认 `/`）。

第一次用先发 `/布谷`，会得到一张按「你想做什么」分组的帮助图：

![使用帮助](docs/help-card.png)

| 指令 | 权限 | 说明 |
| --- | --- | --- |
| `/布谷` | 所有人 | 使用帮助（图片版：按场景分组，命令可直接抄） |
| `/菜谱 列表 [类型/厨具/词] [页码]` | 所有人 | 菜谱目录卡片，可翻页 |
| `/菜谱 [菜名 / 编号]` | 所有人 | 不带参数看统计；带参数出菜谱卡片 |
| `/菜谱 随机 [条件]` | 所有人 | 随手看一道（可按类型/厨具限定） |
| `/菜谱查 <关键词>` | 所有人 | 搜索 / 筛选（关键词可混写） |
| `/星海 <任意词>` | 所有人 | 智能识别区域 / 点位 / 物种 |
| `/星海地图 [区域]` | 所有人 | 区域地图卡片，不带参数列所有区域 |
| `/星海 列表 [大类] [页码]` | 所有人 | 物种图鉴卡片；不带大类先出大类索引 |
| `/星海点位 [区域 / 点位名]` | 所有人 | 给区域出点位清单卡片，给点位名出详情 |
| `/星海查 <物种 / 大类>` | 所有人 | 跨区域搜索 |
| `/友邻 [名字] [分区]` | 所有人 | 友邻名单 / 档案卡；分区可填 喜爱 / 好感 / 反感 / 关于 / 介绍 |
| `/鲜花 [品种 / 花名]` | 所有人 | 品种列表 / 培育配方卡 / 单朵花详情 |
| `/家具 列表 [条件] [页码]` | 所有人 | 家具目录卡片，支持属性筛选和翻页 |
| `/家具 [名称 / 编号]` | 所有人 | 不带参数看统计；带参数出家具详情卡；也可用 `/家具 随机 [条件]` |
| `/家具查 <条件>` | 所有人 | 按名称、分类、品质、细分类型、套组、材质和颜色组合搜索 |
| `/布谷刷新` | 超级用户 | 重新载入随包图鉴并清空运行图片缓存；自定义接口时强制远程刷新 |

### 菜谱搜索

一个查询里可以同时混写食材、菜名、类型、厨具、效果、特征，规则和站点一致：

```
/菜谱 列表           → 目录第 1 页（每页 15 道，5×3）
/菜谱 列表 2          → 第 2 页
/菜谱 列表 简单       → 只看简单类型
/菜谱 列表 煮锅 3     → 煮锅分类的第 3 页
/菜谱 炒鲜蔬          → 精确菜名出卡片
/菜谱 12              → 按编号出卡片
/菜谱 随机 汤羹        → 在汤羹里随机
/菜谱查 苹果          → 「可用苹果烹饪」+「名称含苹果」两组
/菜谱查 煮锅 苹果      → 用苹果做的煮锅菜谱
/菜谱查 秘制          → 只看秘制菜谱
/菜谱查 甜点 煮锅      → 甜点特征 + 煮锅
```

打错字也有救：没命中时会用编辑距离给几个相近的菜名。

支持的筛选值：菜品类型（简单 / 招牌 / 宴客 / 秘制 / 奇迹盛宴）、厨具（煮锅 / 烤箱 / 榨汁机）、
特殊效果（大力播洒 / 大力敲伐 / 钓鱼之力……）、菜品特征（荤菜 / 素菜 / 主食 / 汤羹……）。

### 星海地图

```
/星海                → 星海用法
/星海 列表            → 图鉴大类索引（11 个大类 + 数量 + 代表物种）
/星海 列表 河鱼        → 河鱼图鉴（27 种，每页 32 个，带品质/特产/采集点数量）
/星海 列表 鱼 2        → 口语别名 + 翻页
/星海地图             → 三个区域列表
/星海地图 H83         → 禾夏 H83 区地图卡片（点位 1~15 编号 + 图例）
/星海点位 H83         → 这个区域的点位清单（编号/类型/物种数）
/星海点位 迷途小屋之屿 → 点位详情（昆虫 12 / 树木 3 / 鲜花 3 / 创想卡 1 / 种子 1）
/星海查 三色锦鲤      → 这个物种出现在哪几个点位
```

搜索支持物种名、大类（`鱼`→河鱼/海鱼，`生物`→昆虫/河鱼/海鱼/海岸生物，也认 `树`、`花`、`矿`、`特产`）和点位名。

### 鲜花培育

```
/鲜花            → 花卉品种和产地
/鲜花 百合        → 百合的 3 条配方 + 6 种花色
/鲜花 黄百合      → 单朵花：品质、颜色、产地、由谁培育、能培育出什么
```

### 家具图鉴

```
/家具                → 953 件家具的统计与用法
/家具 列表            → 全部家具目录，每页 15 件，共 64 页
/家具 列表 起居        → 只看起居分类
/家具 列表 蓝色 2      → 蓝色品质的第 2 页
/家具 花叶拼布沙发      → 按准确名称出详情卡
/家具 780             → 按来源稳定编号出详情卡
/家具查 木制 蓝色      → 同时筛选材质和品质
/家具查 花叶拼布       → 按套组或名称搜索
/家具 随机 绿植        → 随机看一件绿植家具
```

详情包含分类、品质、细分类型、套组、描述、颜色、材质和获取途径。来源未提供的字段显示“待核实”。

## 数据来源

- 主要参考：[杏鲍菇手册](https://www.bugubook.cn/)的公开菜谱、植物、友邻、星海与家具资料
- 矮牵牛补充：[星布谷地 WIKI](https://wiki.biligame.com/xbgd/%E7%9F%AE%E7%89%B5%E7%89%9B)
- 原四套图鉴快照日期为 2026 年 12 月 6 日，家具快照日期为 2026 年 12 月 8 日；具体合并规则和待复核条目见[数据核对记录](docs/data-audit.md)
- 1366 张实际引用的菜图、地图、家具图、图标和立绘已随包保存，不依赖原工具站或远程图片服务

旧布谷工具箱域名当前已失效，插件不再在默认模式下访问它，也不会再应用旧版的编号补丁和测试档案补充。

### 数据刷新

- **启动时**在后台载入五套随包图鉴，查询无需等待网络
- 超管发送 `/布谷刷新` 会重新读取随包快照并清空运行图片缓存，随包图片不会被删除
- 配置自定义兼容接口后，才启用按 `BUGU_DATA_CACHE_TTL` 计算的远程定时刷新；失败 10 分钟后重试
- 随包图鉴是固定版本，不会假装已经同步源站的后续改动；需要更新时应重新生成快照并发布新版本

## 常见问题

**Q：图片发不出去 / 只收到文字？**

说明这次没渲染成功（字体缺失、图片下载失败等），插件会自动退化成文字版。
看日志里「渲染失败」的提示，确认 Pillow 已安装、`BUGU_FONT_PATH` 可用。

**Q：会不会被站点限流？**

默认模式不请求远程数据或图片，因此没有这个问题。只有配置自定义兼容接口后才会定时请求；远程图片按 URL 缓存 30 天，遇到 429 会延迟重试。

## 开发

```bash
poetry install
poetry run pytest
poetry run ruff check .
```

目录结构：

```
nonebot_plugin_bugu/
├── __init__.py        # 插件元数据与加载
├── config.py          # 配置项
├── api.py             # 随包数据 / 自定义接口客户端 + 图片缓存
├── catalog/           # 核对后的五套图鉴快照
├── assets/            # 随包菜图、地图、家具图、图标与立绘
├── values.py          # 字段兜底与通用小工具
├── draw.py            # 共用绘制：画布、字体、折行、胶囊、页脚、分页卡片
├── fonts.py           # 中文字体探测
├── runtime.py         # 单例：客户端 / 字体 / 进度
├── commands.py        # 命令注册与分发
└── features/
    ├── common.py      # ReplyEnv 等共用类型
    ├── starsea/       # data / search / render / reply
    ├── recipes/       # data / search / render / reply
    ├── neighbors/     # data / render / reply
    ├── flowers/       # data / render / reply
    └── furniture/     # data / search / render / reply
```

## 许可证

MIT
