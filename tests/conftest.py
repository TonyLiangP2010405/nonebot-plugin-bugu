import json
from pathlib import Path

import nonebot
import pytest
from nonebug import NONEBOT_INIT_KWARGS

FIXTURES = Path(__file__).parent / "fixtures"
BASE_URL = "https://example.test"

# 在收集阶段就初始化：测试文件可以在模块顶层直接 import 插件模块
# （插件的 __init__ 里调用了 require()，没有初始化会直接报错）。
# nonebug 的 session fixture 随后再调用 nonebot.init 时会因为 driver 已存在变成空操作。
NONEBOT_KWARGS = {
    "driver": "~none",
    "command_start": ["/"],
    "superusers": {"10001"},
}
nonebot.init(**NONEBOT_KWARGS)


def pytest_configure(config: pytest.Config) -> None:
    config.stash[NONEBOT_INIT_KWARGS] = NONEBOT_KWARGS


@pytest.fixture(scope="session")
def sample_payload() -> dict:
    return json.loads((FIXTURES / "starsea_sample.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def sample_bytes() -> bytes:
    return (FIXTURES / "starsea_sample.json").read_bytes()


@pytest.fixture
def starsea_data(sample_payload):
    from nonebot_plugin_bugu_starsea.models import parse_starsea

    return parse_starsea(sample_payload, BASE_URL)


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
