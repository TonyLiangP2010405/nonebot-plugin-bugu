# nonebot-plugin-bugu-starsea

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)
[![NoneBot2](https://img.shields.io/badge/NoneBot2-2.2%2B-5B8FF9)](https://nonebot.dev)

星布谷地「**星海地图**」查询插件 —— 数据来自 [布谷工具箱](https://bugu.nsun200512.cc/map)。

把站点上那张带点位标记的星海底图搬进了 QQ：区域地图自动编号 + 图例，
点位详情是一面按大类分组的图标墙，还能按物种名反查「这东西在哪几个岛上有」。

![区域地图](docs/map-card.png)

![点位详情](docs/point-card.png)

## 功能

- **区域地图卡片**：底图 + 编号点位 + 三列图例（点位名、大类、物种数），特殊点位（传送点 / 星门）用品牌黄标出
- **点位详情卡片**：点位头图 + 按大类分组的图标墙，图标外圈颜色对应品质（S 金 / A 紫 / B 蓝 / C 灰），带星屿特产标、鲜花星屿状态角标
- **跨区域搜索**：按物种名、大类（`鱼` / `昆虫` / `树` / `生物`……）或点位名搜，命中物种多的点位排前面
- **物种反查**：直接问「三色锦鲤」，回答品质、分类、详情和出现在哪几个点位
- **智能识别**：一条 `星海 xxx` 自动判断你问的是区域、点位还是物种
- **缓存友好**：数据内存缓存（默认 6 小时）、图片落盘缓存（默认 30 天），不会反复打站点
- **优雅降级**：没装字体 / 底图下载失败时自动改发文字版，不会把命令卡死

## 安装

需要 Python 3.9+ 和 NoneBot2（OneBot V11 适配器）。

### 从源码安装（当前可用）

```bash
git clone https://github.com/TonyLiangP2010405/nonebot-plugin-bugu-starsea
cd nonebot-plugin-bugu-starsea
poetry install
```

或者装到你现有的 bot 环境里：

```bash
pip install git+https://github.com/TonyLiangP2010405/nonebot-plugin-bugu-starsea
```

### 发布到 PyPI 后

```bash
nb plugin install nonebot-plugin-bugu-starsea   # nb-cli
pip install nonebot-plugin-bugu-starsea         # pip
poetry add nonebot-plugin-bugu-starsea          # poetry
```

安装后在 `bot.py` 里正常加载插件即可：

```python
import nonebot
from nonebot.adapters.onebot.v11 import Adapter

nonebot.init()
driver = nonebot.get_driver()
driver.register_adapter(Adapter)
nonebot.load_builtin_plugins()
nonebot.load_plugin("nonebot_plugin_bugu_starsea")
```

## 配置

配置项写在 NoneBot 项目的 `.env` 里，全部都有默认值，**不配也能直接用**。

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `BUGU_API_BASE` | `https://bugu.nsun200512.cc` | 数据站点地址 |
| `BUGU_REQUEST_TIMEOUT` | `15.0` | 单次请求超时（秒） |
| `BUGU_DATA_CACHE_TTL` | `21600` | 星海数据内存缓存时长（秒） |
| `BUGU_IMAGE_CACHE_TTL` | `2592000` | 底图 / 图标 / 头图磁盘缓存时长（秒） |
| `BUGU_IMAGE_ENABLED` | `true` | 是否出图；关闭后只发文字 |
| `BUGU_COOLDOWN_SECONDS` | `3` | 同一用户两次出图的最小间隔（秒），`0` 不限制 |
| `BUGU_SEARCH_LIMIT` | `12` | 一次搜索最多列多少个点位（上限 50） |
| `BUGU_FONT_PATH` | `（空）` | 中文字体路径，留空自动探测系统字体 |
| `BUGU_FONT_INDEX` | `0` | 字体索引（`.ttc` 集合文件用） |
| `BUGU_BOLD_FONT_PATH` | `（空）` | 粗体字体路径，留空用常规体加描边模拟 |
| `BUGU_BOLD_FONT_INDEX` | `0` | 粗体字体索引 |

### 关于字体

渲染中文需要中文字体。插件会按顺序自动探测：

- **macOS**：`Hiragino Sans GB` → `PingFang SC` → `STHeiti` → `Songti SC` → `Arial Unicode MS`
- **Linux**：`Noto Sans CJK` → `WenQuanYi Zen Hei / Micro Hei` → `AR PL UMing`
- **Windows**：`Microsoft YaHei` → `SimHei` → `SimSun`

自动探测不到（或想换个风格）时指定：

```env
BUGU_FONT_PATH=/usr/share/fonts/truetype/custom/MyFont.ttf
```

实在没有字体也不会报错，只是改成发文字版。

## 使用方法

| 指令 | 权限 | 范围 | 说明 |
| --- | --- | --- | --- |
| `/星海` | 所有人 | 群聊 / 私聊 | 使用说明 |
| `/星海 <任意词>` | 所有人 | 群聊 / 私聊 | 智能识别区域 / 点位 / 物种 |
| `/星海地图 [区域]` | 所有人 | 群聊 / 私聊 | 不带参数列出所有区域；带参数出区域地图卡片 |
| `/星海点位 <点位名>` | 所有人 | 群聊 / 私聊 | 点位详情卡片 |
| `/星海查 <关键词>` | 所有人 | 群聊 / 私聊 | 按物种 / 大类 / 点位名跨区域搜索 |
| `/星海刷新` | 超级用户 | 群聊 / 私聊 | 强制刷新数据并清空图片缓存 |

命令前缀跟随 NoneBot 的 `command_start` 配置。

### 示例

```
用户：/星海地图 H83
机器人：（禾夏H83区 地图卡片，点位 1~15 编号 + 图例）

用户：/星海点位 迷途小屋之屿
机器人：（点位详情卡片：昆虫 12 / 树木 3 / 鲜花 3 / 创想卡 1 / 种子 1）

用户：/星海查 三色锦鲤
机器人：三色锦鲤
        河鱼 · 紫色品质
        详情：……
        出现在 2 个点位：
        · 心海之屿（禾夏H83区）
        · 港岸之屿（塔法T31区）

用户：/星海 鱼
机器人：星海地图 · 搜索「鱼」
        命中 7 个点位
        1. 滩岸小憩之屿（禾夏H83区）
           命中 5 种：……
```

### 搜索规则

搜索逻辑和站点搜索框一致：

- 物种名包含关键词，或
- 大类命中 —— `鱼` 命中的是 `河鱼` / `海鱼`；`生物` 命中的是 `昆虫` / `河鱼` / `海鱼` / `海岸生物`；也认 `树`、`花`、`矿`、`特产` 这些口语说法
- 点位名包含关键词

排序：命中物种多的点位在前，纯点位名命中的在后。

## 数据来源

- 页面：<https://bugu.nsun200512.cc/map>
- 接口：`/api/starsea`（一次请求拿到三张地图、全部点位和物种总表）
- 图片：底图 / 点位头图 / 物种图标都从同站点下载并本地缓存

本插件只是把站点数据做成了聊天查询，**数据版权归布谷工具箱所有**。站点新增区域或修改点位后，
最迟等数据缓存过期（默认 6 小时），或让超管发一次 `/星海刷新` 即可同步。

## 常见问题

**Q：图片发不出去 / 只收到文字？**

说明这次没渲染成功（字体缺失、底图下载失败等），插件会自动退化成文字版。
看日志里 `星海地图...渲染失败` 的提示；确认 Pillow 已安装、`BUGU_FONT_PATH` 可用。

**Q：能查菜谱吗？**

目前只做了 `/map` 这块（星海地图）。菜谱、友邻备忘、鲜花培育是站点的其它模块，
数据接口不同，后续可以按同样的方式扩展。

**Q：会不会被站点限流？**

插件默认每次启动只拉一次数据（缓存 6 小时），图片按 URL 缓存 30 天，正常使用打不了几发请求。
如果站点返回 429，会提示「请求太频繁」，等一会儿再试即可。

## 开发

```bash
poetry install
poetry run pytest
poetry run ruff check .
```

目录结构：

```
nonebot_plugin_bugu_starsea/
├── __init__.py     # 插件元数据与加载
├── config.py       # 配置项
├── models.py       # 接口数据模型
├── api.py          # 客户端 + 内存 / 磁盘缓存
├── search.py       # 区域 / 点位 / 物种 / 搜索
├── text.py         # 文字版回复
├── render.py       # Pillow 卡片渲染
├── fonts.py        # 中文字体探测
├── runtime.py      # 单例：客户端与字体
└── commands.py     # 命令与回复编排
```

## 许可证

MIT
