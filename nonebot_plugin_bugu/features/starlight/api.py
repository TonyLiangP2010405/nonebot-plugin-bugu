"""星光小站接口。公开查询短期缓存，带身份的请求单独处理。"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from typing import Any

import httpx

from ...api import BuguError
from ...config import STARLIGHT_ORIGIN


class StarlightClient:
    def __init__(self, timeout: float, ttl: int = 30, *, transport=None) -> None:
        self.ttl = ttl
        self.http = httpx.AsyncClient(
            base_url=f"{STARLIGHT_ORIGIN}/api/",
            timeout=timeout,
            transport=transport,
            headers={"Accept": "application/json", "User-Agent": "nonebot-plugin-bugu"},
        )
        self._cache: OrderedDict = OrderedDict()
        self._requests = asyncio.Semaphore(4)

    async def aclose(self) -> None:
        await self.http.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        body: dict | None = None,
        form: dict | None = None,
        files: list | None = None,
        public: bool = False,
        timeout: float | None = None,
    ) -> dict:
        options: dict[str, Any] = {"params": params, "json": body, "data": form, "files": files}
        if timeout is not None:
            options["timeout"] = timeout

        key = (path, tuple(sorted((params or {}).items())))
        cacheable = public and method == "GET" and self.ttl > 0
        async with self._requests:
            cached = self._cache.get(key) if cacheable else None
            if cached and time.monotonic() < cached[0]:
                self._cache.move_to_end(key)
                return cached[1]
            try:
                response = await self.http.request(method, path.lstrip("/"), **options)
            except httpx.HTTPError as exc:
                if method == "GET":
                    raise BuguError("星光小站暂时无法连接") from exc
                raise BuguError("星光小站未返回操作结果，请先核对记录再重试") from exc

        if response.status_code == 429:
            raise BuguError("星光小站请求过于频繁，请稍后再试")
        if response.status_code == 404:
            raise BuguError("星光小站没有找到这条记录")
        if response.status_code >= 500:
            if method != "GET":
                raise BuguError("星光小站未确认操作结果，请先核对记录再重试")
            raise BuguError("星光小站暂时不可用，请稍后再试")
        try:
            result = response.json()
        except ValueError as exc:
            raise BuguError("星光小站返回了无法读取的内容") from exc
        if not isinstance(result, dict):
            raise BuguError("星光小站返回了意外的数据结构")
        if not response.is_success or result.get("success") is not True:
            if response.is_success and "success" not in result:
                raise BuguError("星光小站返回了意外的数据结构")
            message = result.get("message") or result.get("error")
            if not isinstance(message, str):
                message = "请求未成功"
            raise BuguError(f"星光小站：{' '.join(message.split())[:180]}")
        if method != "GET":
            self._cache.clear()
        if cacheable:
            self._cache[key] = (time.monotonic() + self.ttl, result)
            self._cache.move_to_end(key)
            if len(self._cache) > 192:
                self._cache.popitem(last=False)
        return result

    async def data(self, path: str, **params) -> Any:
        return (await self.request("GET", path, params=params, public=True)).get("data")

    async def get_preview(self, url: str) -> bytes | None:
        """预览图只读星光小站自身的上传目录，可随时舍弃。"""
        if not url.startswith(f"{STARLIGHT_ORIGIN}/uploads/"):
            return None
        try:
            async with (
                self._requests,
                self.http.stream(
                    "GET", url, headers={"Accept": "image/*"}, follow_redirects=False
                ) as response,
            ):
                if not response.is_success or not response.headers.get(
                    "content-type", ""
                ).startswith("image/"):
                    return None
                result = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(result) + len(chunk) > 4 * 1024 * 1024:
                        return None
                    result.extend(chunk)
                return bytes(result)
        except httpx.HTTPError:
            return None
