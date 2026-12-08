import json
from pathlib import Path
from typing import Dict, Optional

import nonebot
import pytest
from nonebug import NONEBOT_INIT_KWARGS

FIXTURES = Path(__file__).parent / "fixtures"
BASE_URL = "https://example.test"

# 在收集阶段就初始化：测试文件可以在模块顶层直接 import 插件模块
# （插件的 __init__ 里调用了 require()，没有初始化会直接报错）。
NONEBOT_KWARGS = {
    "driver": "~none",
    "command_start": ["/"],
    "superusers": {"10001"},
}
nonebot.init(**NONEBOT_KWARGS)


def pytest_configure(config: pytest.Config) -> None:
    config.stash[NONEBOT_INIT_KWARGS] = NONEBOT_KWARGS


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def starsea_payload() -> dict:
    return _load("starsea_sample.json")


@pytest.fixture(scope="session")
def recipes_payload() -> dict:
    return _load("recipes_sample.json")


@pytest.fixture(scope="session")
def neighbors_payload() -> dict:
    return _load("neighbors_sample.json")


@pytest.fixture(scope="session")
def flowers_payload() -> dict:
    return _load("flowers_sample.json")


@pytest.fixture(scope="session")
def furniture_payload() -> dict:
    return _load("furniture_sample.json")


@pytest.fixture
def starsea_data(starsea_payload):
    from nonebot_plugin_bugu.features.starsea.data import parse_starsea

    return parse_starsea(starsea_payload, BASE_URL)


@pytest.fixture
def recipe_book(recipes_payload):
    from nonebot_plugin_bugu.features.recipes.data import parse_recipes

    return parse_recipes(recipes_payload, BASE_URL)


@pytest.fixture
def neighbor_book(neighbors_payload):
    from nonebot_plugin_bugu.features.neighbors.data import parse_neighbors

    return parse_neighbors(neighbors_payload, BASE_URL)


@pytest.fixture
def flower_book(flowers_payload):
    from nonebot_plugin_bugu.features.flowers.data import parse_flowers

    return parse_flowers(flowers_payload, BASE_URL)


@pytest.fixture
def furniture_book(furniture_payload):
    from nonebot_plugin_bugu.features.furniture.data import parse_furniture

    return parse_furniture(furniture_payload, BASE_URL)


class FakeClient:
    """不出网的客户端替身；缺的数据用 None 表示。"""

    def __init__(
        self,
        starsea=None,
        recipes=None,
        neighbors=None,
        flowers=None,
        furniture=None,
        images: Optional[Dict[str, bytes]] = None,
    ) -> None:
        self.starsea = starsea
        self.recipes = recipes
        self.neighbors = neighbors
        self.flowers = flowers
        self.furniture = furniture
        self.images = images or {}
        self.image_cache = None
        self.calls = {"starsea": 0, "recipes": 0, "neighbors": 0, "flowers": 0, "furniture": 0}

    async def get_starsea(self, force: bool = False):
        self.calls["starsea"] += 1
        return self.starsea

    async def get_recipes(self, force: bool = False):
        self.calls["recipes"] += 1
        return self.recipes

    async def get_neighbors(self, force: bool = False):
        self.calls["neighbors"] += 1
        return self.neighbors

    async def get_flowers(self, force: bool = False):
        self.calls["flowers"] += 1
        return self.flowers

    async def get_furniture(self, force: bool = False):
        self.calls["furniture"] += 1
        return self.furniture

    async def get_image(self, url: str):
        return self.images.get(url)

    async def get_images(self, urls, concurrency: int = 8):
        return {url: self.images.get(url) for url in dict.fromkeys(urls) if url}

    def clear_image_cache(self) -> int:
        return 0


@pytest.fixture
def fake_client(starsea_data, recipe_book, neighbor_book, flower_book, furniture_book):
    return FakeClient(
        starsea=starsea_data,
        recipes=recipe_book,
        neighbors=neighbor_book,
        flowers=flower_book,
        furniture=furniture_book,
    )


@pytest.fixture
def make_event():
    """构造一个 OneBot V11 私聊消息事件。"""

    def factory(text: str, user_id: int = 123456):
        from nonebot.adapters.onebot.v11 import Message, PrivateMessageEvent
        from nonebot.adapters.onebot.v11.event import Sender

        message = Message(text)
        return PrivateMessageEvent(
            time=1700000000,
            self_id=10000,
            message_id=1,
            post_type="message",
            sub_type="friend",
            user_id=user_id,
            message_type="private",
            message=message,
            original_message=message,
            raw_message=text,
            font=0,
            sender=Sender(user_id=user_id, nickname="测试"),
            to_me=True,
        )

    return factory
