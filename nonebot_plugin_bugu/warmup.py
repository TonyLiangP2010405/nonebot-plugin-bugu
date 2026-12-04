"""后台预热：定时把四套数据刷一遍，保证缓存常热。

不依赖 apscheduler：启动时起一个 asyncio 任务，按「数据缓存 TTL 的一半」
循环刷新（最低 30 分钟），进程关闭时取消。

这样仓库里的数据不会等到有人查、发现过期了才去拉：
最坏情况也只是「上次刷新后站点刚好更新」，而不是「6 小时前的旧数据」。
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any, Optional

import nonebot
from nonebot.log import logger

from .api import BuguClient, BuguError
from .config import Config
from .runtime import get_client, get_config

# 刷新间隔下限：即使把缓存 TTL 调得很小，也别把站点当靶子打
MIN_INTERVAL = 30 * 60
# 刷新失败后的重试间隔
RETRY_INTERVAL = 10 * 60

TASK_ATTR = "_bugu_warmup_task"
REGISTERED_ATTR = "_bugu_warmup_registered"


def refresh_interval(config: Config) -> int:
    """刷新间隔：缓存 TTL 的一半，最低 30 分钟。

    TTL 默认 6 小时 → 每 3 小时刷一次，永远在过期前把数据换新。
    """
    ttl = max(0, int(config.bugu_data_cache_ttl))
    if ttl <= 0:
        return MIN_INTERVAL
    return max(MIN_INTERVAL, ttl // 2)


async def refresh_once(client: Optional[BuguClient] = None) -> dict:
    """立刻把四套数据刷一遍，返回各模块的快照。"""
    if client is None:
        client = get_client(get_config())
    data = await client.preload_all(force=True)
    logger.info(
        "布谷工具箱缓存已刷新："
        f"菜谱 {data['recipes'].count} 道 · "
        f"星海 {data['starsea'].point_count} 点位 / {data['starsea'].species_count} 物种 · "
        f"友邻 {len(data['neighbors'].neighbors)} 位 · "
        f"鲜花 {len(data['flowers'].flowers)} 朵"
    )
    return data


async def _run() -> None:
    client: Optional[BuguClient] = None
    delay = 0.0  # 第一轮立即执行，相当于启动预热
    while True:
        try:
            # 即使是 0 也要 sleep：让出事件循环，避免空转
            await asyncio.sleep(delay)
            if client is None:
                client = get_client(get_config())
            await refresh_once(client)
            delay = float(refresh_interval(get_config()))
        except asyncio.CancelledError:
            raise
        except BuguError as exc:
            logger.warning(
                f"布谷工具箱定时刷新失败：{exc.message}，{RETRY_INTERVAL // 60} 分钟后重试"
            )
            delay = float(RETRY_INTERVAL)
        except Exception:
            logger.opt(exception=True).error("布谷工具箱定时刷新异常，稍后重试")
            delay = float(RETRY_INTERVAL)


async def _start() -> None:
    driver = nonebot.get_driver()
    old = getattr(driver, TASK_ATTR, None)
    if old is not None and not old.done():
        old.cancel()
        with suppress(asyncio.CancelledError):
            await old
    task = asyncio.create_task(_run(), name="bugu-warmup")
    setattr(driver, TASK_ATTR, task)


async def _stop() -> None:
    driver = nonebot.get_driver()
    task = getattr(driver, TASK_ATTR, None)
    if task is None:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    setattr(driver, TASK_ATTR, None)


def setup() -> None:
    """注册启动 / 关闭钩子；重复加载插件时不会叠加多条循环。"""
    try:
        driver = nonebot.get_driver()
    except Exception:  # 没初始化 driver（纯单测）
        return
    if getattr(driver, REGISTERED_ATTR, False):
        return
    setattr(driver, REGISTERED_ATTR, True)
    driver.on_startup(_start)
    driver.on_shutdown(_stop)


def current_task() -> Optional[Any]:
    """调试用：看当前后台任务在不在。"""
    try:
        return getattr(nonebot.get_driver(), TASK_ATTR, None)
    except Exception:
        return None
