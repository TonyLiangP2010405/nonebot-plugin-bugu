"""布谷工具箱接口客户端：拉数据、下图片、做缓存。

设计要点：

* **数据**放内存，按 ``bugu_data_cache_ttl`` 过期；并发请求共用一把锁，
  避免多个群同时触发时把站点打一遍。
* **图片**落磁盘（底图 / 点位头图 / 物种图标几百 KB），按 URL 的 sha1 命名，
  同一个 URL 只下一次；文件按 ``bugu_image_cache_ttl`` 过期。
* 所有网络异常都收敛成 :class:`BuguError`，带上可以直接发给用户的中文说明。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from .models import StarSeaData, parse_starsea

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 nonebot-plugin-bugu-starsea"
)


class BuguError(RuntimeError):
    """接口 / 渲染过程中可以直接展示给用户的错误。"""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class ImageCache:
    """按 URL 哈希落盘的图片缓存。"""

    def __init__(self, root: Path, ttl: int) -> None:
        self.root = Path(root)
        self.ttl = max(0, int(ttl))

    def path_for(self, url: str) -> Path:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        suffix = ".png"
        path_part = url.split("?", 1)[0]
        raw_suffix = Path(path_part).suffix.lower()
        if raw_suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            suffix = raw_suffix
        return self.root / digest[:2] / f"{digest}{suffix}"

    def read(self, url: str, *, ignore_ttl: bool = False) -> Optional[bytes]:
        path = self.path_for(url)
        try:
            stat = path.stat()
        except OSError:
            return None
        if not ignore_ttl and self.ttl and time.time() - stat.st_mtime > self.ttl:
            return None
        try:
            return path.read_bytes()
        except OSError:
            return None

    def write(self, url: str, data: bytes) -> None:
        path = self.path_for(url)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
        except OSError:
            # 缓存写失败不影响本次结果，下次重新下载即可
            pass

    def clear(self) -> int:
        """清空缓存目录，返回删掉的文件数。"""
        removed = 0
        if not self.root.exists():
            return removed
        for path in self.root.rglob("*"):
            if path.is_file():
                try:
                    path.unlink()
                    removed += 1
                except OSError:
                    continue
        return removed


class StarSeaClient:
    """星海数据 + 图片的统一入口。"""

    def __init__(
        self,
        *,
        api_base: str,
        timeout: float = 15.0,
        data_ttl: int = 6 * 60 * 60,
        image_cache: Optional[ImageCache] = None,
        user_agent: str = DEFAULT_USER_AGENT,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout
        self.data_ttl = max(0, int(data_ttl))
        self.image_cache = image_cache
        self.user_agent = user_agent
        self.transport = transport

        self._client: Optional[httpx.AsyncClient] = None
        # 锁要等第一次 await 时再建：Python 3.9 的 asyncio.Lock 会在构造时绑事件循环，
        # 万一客户端是在没有运行循环的环境里创建的就容易踩「另一个循环」的坑。
        self._data_lock: Optional[asyncio.Lock] = None
        self._image_lock_guard: Optional[asyncio.Lock] = None
        self._data: Optional[StarSeaData] = None
        self._data_at: float = 0.0
        self._image_locks: Dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------ 生命周期

    def _lock(self, name: str) -> asyncio.Lock:
        lock = getattr(self, name)
        if lock is None:
            lock = asyncio.Lock()
            setattr(self, name, lock)
        return lock

    def _http(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                transport=self.transport,
                follow_redirects=True,
                headers={
                    "User-Agent": self.user_agent,
                    "Referer": self.api_base + "/",
                    "Accept": "application/json,image/*,*/*",
                },
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    # ---------------------------------------------------------------- 请求

    async def _get_bytes(self, url: str) -> bytes:
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                response = await self._http().get(url)
                if response.status_code == 429:
                    raise BuguError("布谷工具箱请求太频繁了（HTTP 429），过一会儿再试")
                if response.status_code >= 400:
                    raise BuguError(f"布谷工具箱返回了 HTTP {response.status_code}")
                return response.content
            except BuguError:
                raise
            except httpx.TimeoutException as exc:
                last_error = exc
            except httpx.HTTPError as exc:
                last_error = exc
            if attempt == 0:
                await asyncio.sleep(0.6)
        raise BuguError("连不上布谷工具箱（网络超时或站点不可达）", detail=str(last_error or ""))

    async def _get_json(self, path: str) -> Any:
        url = f"{self.api_base}{path}"
        raw = await self._get_bytes(url)
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise BuguError("布谷工具箱返回的内容不是合法 JSON", detail=str(exc)) from exc
        if isinstance(payload, dict) and payload.get("error"):
            raise BuguError(f"布谷工具箱提示：{payload['error']}")
        return payload

    # ---------------------------------------------------------------- 数据

    async def get_data(self, *, force: bool = False) -> StarSeaData:
        """取星海数据（带内存缓存）。"""
        now = time.monotonic()
        if not force and self._data is not None and now - self._data_at < self.data_ttl:
            return self._data

        async with self._lock("_data_lock"):
            now = time.monotonic()
            if not force and self._data is not None and now - self._data_at < self.data_ttl:
                return self._data
            payload = await self._get_json("/api/starsea")
            try:
                data = parse_starsea(payload, self.api_base)
            except ValueError as exc:
                raise BuguError(f"布谷工具箱的数据解析失败：{exc}") from exc
            data.fetched_at = time.time()
            self._data = data
            self._data_at = time.monotonic()
            return data

    # ---------------------------------------------------------------- 图片

    def _lock_for(self, url: str) -> asyncio.Lock:
        lock = self._image_locks.get(url)
        if lock is None:
            lock = asyncio.Lock()
            self._image_locks[url] = lock
        return lock

    async def get_image(self, url: str) -> Optional[bytes]:
        """取一张图片，优先走磁盘缓存；失败返回 ``None``（渲染端会画占位）。"""
        if not url:
            return None
        cache = self.image_cache
        if cache is not None:
            cached = cache.read(url)
            if cached is not None:
                return cached

        async with self._lock("_image_lock_guard"):
            lock = self._lock_for(url)
        async with lock:
            if cache is not None:
                cached = cache.read(url)
                if cached is not None:
                    return cached
            try:
                data = await self._get_bytes(url)
            except BuguError:
                return None
            if not data:
                return None
            if cache is not None:
                cache.write(url, data)
            return data

    async def get_images(self, urls, *, concurrency: int = 8) -> Dict[str, Optional[bytes]]:
        """并发下载一组图片（``{url: bytes|None}``）。"""
        unique = [u for u in dict.fromkeys(urls) if u]
        if not unique:
            return {}
        semaphore = asyncio.Semaphore(max(1, concurrency))

        async def worker(url: str) -> tuple[str, Optional[bytes]]:
            async with semaphore:
                return url, await self.get_image(url)

        results = await asyncio.gather(*(worker(u) for u in unique))
        return dict(results)
