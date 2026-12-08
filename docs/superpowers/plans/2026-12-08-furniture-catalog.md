# Furniture Catalog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 增加完整收录公测 1.0 的 953 件家具、支持搜索筛选和离线图片目录/详情的家具图鉴。

**Architecture:** 新增独立 `features/furniture` 模块，沿用现有数据解析、命令回复和 Pillow 渲染分层。稳定数据与全部家具图随包保存，通过现有 `BuguClient` 快照机制加载，不引入新依赖。

**Tech Stack:** Python 3.9+、NoneBot2、OneBot V11、httpx、Pillow、pytest、nonebug、Ruff、Poetry。

**Spec:** `docs/superpowers/specs/2026-12-08-furniture-catalog-design.md`

## Global Constraints

- 完整收录 953 个唯一 ID、953 个唯一名称，保留来源的不连续 ID，不重编号。
- 默认查询与出图不得访问网络；全部实际引用的 953 张家具图必须随包且可解码。
- 空字段明确显示“待核实”，不得猜测售价、材料或其他缺失资料。
- 不保存今日店铺、心愿人数等动态或用户相关数据，不加入服装和杂物模块。
- 沿用现有命令、文字降级、异步线程渲染和冷却机制。

## Review Focus

- 名称含空格、分类与页码相邻：最后纯数字仅在列表命令中作为页码，详情编号仍能查询；由 Task 2 命令测试覆盖。
- 空描述、空套组、空颜色/材质/来源：详情不得崩溃或显示空白标签；由 Task 1 解析和 Task 2 渲染测试覆盖。
- 多命中、无命中、相近名称：分别返回结果清单和可用建议，不随机选错家具；由 Task 2 回复测试覆盖。
- 材质和颜色为逗号组合值：按单个材质/颜色过滤也应命中；由 Task 1 搜索测试覆盖。
- 缺图或字体不可用：目录/详情退化为完整文字，不抛异常；由 Task 2 和 Task 3 测试覆盖。

---

### Task 1: 家具数据模型与搜索

**Files:**
- Create: `nonebot_plugin_bugu/features/furniture/__init__.py`
- Create: `nonebot_plugin_bugu/features/furniture/data.py`
- Create: `nonebot_plugin_bugu/features/furniture/search.py`
- Create: `tests/fixtures/furniture_sample.json`
- Create: `tests/test_furniture_data.py`
- Modify: `tests/conftest.py`

**Interfaces:**
- Produces: `Furniture`、`FurnitureBook`、`parse_furniture(payload: dict, base: str) -> FurnitureBook`。
- `FurnitureBook.by_id(number: int)`、`find_exact(query: str)`、`count`、`filter_options()`。
- Produces: `search(book: FurnitureBook, query: str) -> List[Furniture]`；空查询返回全部，条件按 AND 组合。

- [ ] **Step 1: Write the failing parser and search tests**

样本至少含手工图桌、花叶拼布沙发和一条缺可选字段记录。断言绝对图片 URL、稳定 ID、空字段保留、名称/编号精确查询、名称模糊搜索，以及 `起居 蓝色`、`木制`、`橙色` 等筛选。无效 payload 和空家具列表必须抛 `ValueError`。

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest tests/test_furniture_data.py -v`
Expected: FAIL，家具模块尚不存在。

- [ ] **Step 3: Implement the data model and search**

数据字段使用 `id/name/category/quality/sub_type/series_name/description/colors/materials/acquire_method/icon`。解析来源的 `subType/seriesName/colorName/materialName/acquireMethod/iconUrl`，颜色和材质拆成列表。筛选选项包含分类、品质、细分类型、套组、材质、颜色及计数；单值材质/颜色匹配组合字段中的任一项。

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_furniture_data.py -v`
Expected: PASS。

### Task 2: 家具文字回复与图片卡片

**Files:**
- Create: `nonebot_plugin_bugu/features/furniture/reply.py`
- Create: `nonebot_plugin_bugu/features/furniture/render.py`
- Create: `tests/test_furniture_reply.py`
- Create: `tests/test_furniture_render.py`

**Interfaces:**
- Consumes: Task 1 的 `FurnitureBook`、`Furniture`、`search` 和现有 `ReplyEnv/render_card/paginate`。
- Produces: `reply_furniture(arg: str, env: ReplyEnv) -> Reply`、`reply_search(arg: str, env: ReplyEnv) -> Reply`。
- Produces: `render_furniture_card(...)`、`render_furniture_catalog(...)`，返回 PNG bytes。

- [ ] **Step 1: Write the failing reply and rendering tests**

覆盖空参数统计、名称/ID 详情、目录筛选分页、随机、唯一/多个/零搜索命中、文字降级、缺失可选字段和长名称。图片测试断言 PNG magic、尺寸、实际家具图参与渲染，并验证所有页码被限制在有效范围。

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest tests/test_furniture_reply.py tests/test_furniture_render.py -v`
Expected: FAIL，回复和渲染函数尚不存在。

- [ ] **Step 3: Implement text replies and cards**

实现 `/家具`、`列表`、`随机`、`家具查` 逻辑；目录每页 15 件、5 列，详情沿用现有深色卡片风格。缺字段显示“待核实”，缺图用“家”占位，文字版始终包含所有稳定详情字段。渲染通过 `asyncio.to_thread` 的现有包装执行。

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_furniture_reply.py tests/test_furniture_render.py -v`
Expected: PASS。

### Task 3: 客户端、命令与完整随包快照

**Files:**
- Modify: `nonebot_plugin_bugu/api.py`
- Modify: `nonebot_plugin_bugu/commands.py`
- Modify: `nonebot_plugin_bugu/warmup.py`
- Modify: `nonebot_plugin_bugu/__init__.py`
- Modify: `nonebot_plugin_bugu/help_card.py`
- Modify: `tests/conftest.py`
- Modify: `tests/test_api.py`
- Modify: `tests/test_commands.py`
- Modify: `tests/test_warmup.py`
- Modify: `tests/test_offline.py`
- Create: `nonebot_plugin_bugu/catalog/offline_furniture.json`
- Create: `nonebot_plugin_bugu/assets/**` 中 953 张哈希命名家具图

**Interfaces:**
- Produces: `BuguClient.get_furniture(force: bool = False) -> FurnitureBook`；`preload_all()` 增加 `furniture` 键。
- Produces: matcher `furniture = on_command("家具", aliases={"家具图鉴"}, ...)` 和 `furniture_search = on_command("家具查", aliases={"家具搜索"}, ...)`。
- 快照格式：`{"set":"beta","snapshotDate":"2026-12-08","source":...,"furniture":[...],"filters":{...}}`。

- [ ] **Step 1: Write the failing integration tests**

扩展 FakeClient、API 路由和刷新预期。断言 `/家具` 与 `/家具查` 分发、帮助包含家具入口、五套数据预载，以及默认源无网络时仍能加载家具。

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest tests/test_api.py tests/test_commands.py tests/test_warmup.py tests/test_offline.py tests/test_help_card.py -v`
Expected: FAIL，家具客户端和命令尚未接入。

- [ ] **Step 3: Integrate the client, commands, warmup and help**

自定义兼容接口路径使用 `/api/furniture`，默认源读取 `offline_furniture.json`。帮助加入目录、详情、搜索示例；刷新日志增加家具总数。

- [ ] **Step 4: Generate and validate the complete snapshot**

从公开接口 10 页（每页 100 件）抓取并断言 `total=953`、实际记录 953、ID/名称各 953 个唯一值；保存公开稳定字段及筛选选项，移除动态店铺字段。下载全部 `iconUrl` 到现有 `ImageCache` 哈希路径，HTTP 失败必须重试并最终报错，逐张用 Pillow 解码。

- [ ] **Step 5: Run integration and offline tests**

Run: `poetry run pytest tests/test_api.py tests/test_commands.py tests/test_warmup.py tests/test_offline.py tests/test_help_card.py -v`
Expected: PASS。

### Task 4: 全量数据核对、文档与交付验证

**Files:**
- Create: `tests/test_furniture_catalog.py`
- Modify: `tests/test_assets.py`
- Modify: `tests/test_current_catalog.py`
- Modify: `README.md`
- Modify: `docs/data-audit.md`
- Modify: `pyproject.toml`
- Create: `docs/furniture-card.png`
- Create: `docs/furniture-catalog.png`
- Modify: `docs/help-card.png`

**Interfaces:**
- Consumes: 完整 `FurnitureBook`、953 张随包图片和 Task 2 的渲染函数。

- [ ] **Step 1: Write full-catalog integrity tests**

断言 953 件、953 个唯一 ID/名称、分类计数总和 953、代表家具字段、ID 1–977 的缺号不被填补、所有图标 URL 唯一且都有随包文件。验证网络禁用时目录和详情均返回 PNG。

- [ ] **Step 2: Run full-catalog tests**

Run: `poetry run pytest tests/test_furniture_catalog.py tests/test_assets.py tests/test_current_catalog.py -v`
Expected: PASS；任何缺图、坏图或数量不符都必须先修正再继续。

- [ ] **Step 3: Update documentation and sample cards**

README 改为五类图鉴，写明 953 件、命令、筛选、数据来源和离线资源数量；数据核对记录说明空字段与动态数据边界。生成家具详情、目录和帮助示例图并实际查看。

- [ ] **Step 4: Run the complete verification suite**

Run: `poetry run pytest && poetry run ruff check . && poetry run python -m compileall nonebot_plugin_bugu && poetry build`
Expected: 全部测试、lint、编译和构建通过；构建包包含快照与全部家具图。

- [ ] **Step 5: Inspect repository state**

Run: `git status --short`
Expected: 仅包含本功能需要的数据、图片、代码、测试、文档和构建产物；不提交缓存或临时抓取文件。未经用户后续要求，不推送 GitHub 或 PyPI。
