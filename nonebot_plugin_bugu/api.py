"""图鉴数据、图片与缓存的统一入口。

默认配置使用随包快照和随包图片，强制刷新只会重新载入快照，不访问网络。
自定义 ``bugu_api_base`` 可接入兼容的 bootstrap / starsea / neighbors / flowers /
furniture 接口；此时数据按 TTL 缓存，远程图片按 URL 的 SHA-1 落盘。

网络异常统一收敛成可以直接提示用户的 :class:`BuguError`。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import httpx

from .config import DEFAULT_API_BASE
from .features.flowers.data import FlowerBook, parse_flowers
from .features.furniture.data import FurnitureBook, parse_furniture
from .features.neighbors.data import NeighborBook, parse_neighbors
from .features.recipes.data import RecipeBook, parse_recipes
from .features.starsea.data import StarSeaData, parse_starsea

CATALOG_DIR = Path(__file__).parent / "catalog"
BUNDLED_IMAGE_DIR = Path(__file__).parent / "assets"

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 nonebot-plugin-bugu"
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
        raw_suffix = Path(url.split("?", 1)[0]).suffix.lower()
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


class BuguClient:
    """五个模块的数据 + 图片统一入口。"""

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
        # 锁惰性创建：Python 3.9 的 asyncio.Lock 构造时会绑事件循环，
        # 客户端如果在没有运行循环时被创建就麻烦了。
        self._locks: Dict[str, asyncio.Lock] = {}
        self._cache: Dict[str, Tuple[float, Any]] = {}
        self._bundled: Dict[str, Any] = {}
        self._origin_unreachable = False

    # ------------------------------------------------------------ 生命周期

    def _lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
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

    def clear_image_cache(self) -> int:
        return self.image_cache.clear() if self.image_cache is not None else 0

    # ---------------------------------------------------------------- 请求

    async def _get_bytes(self, url: str) -> bytes:
        last_error: Optional[Exception] = None
        is_default_origin = self.api_base == DEFAULT_API_BASE and url.startswith(DEFAULT_API_BASE + "/")
        for attempt in range(2):
            try:
                response = await self._http().get(url)
                if is_default_origin:
                    self._origin_unreachable = False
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
        if is_default_origin:
            self._origin_unreachable = True
        raise BuguError("连不上布谷工具箱（网络超时或站点不可达）", detail=str(last_error or ""))

    async def _get_json(self, path: str) -> Any:
        raw = await self._get_bytes(f"{self.api_base}{path}")
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise BuguError("布谷工具箱返回的内容不是合法 JSON", detail=str(exc)) from exc
        if isinstance(payload, dict) and payload.get("error"):
            raise BuguError(f"布谷工具箱提示：{payload['error']}")
        return payload

    async def _cached(
        self,
        key: str,
        path: str,
        parser: Callable[[Dict[str, Any], str], Any],
        *,
        force: bool = False,
    ) -> Any:
        entry = self._cache.get(key)
        if self.api_base == DEFAULT_API_BASE:
            if not force and entry is not None:
                return entry[1]
            if force or key not in self._bundled:
                snapshot = CATALOG_DIR / f"offline_{key}.json"
                self._bundled[key] = parser(json.loads(snapshot.read_text(encoding="utf-8")), self.api_base)
            value = self._bundled[key]
            if force:
                self._cache[key] = (time.monotonic(), value)
            return value

        if not force and entry is not None and time.monotonic() - entry[0] < self.data_ttl:
            return entry[1]

        async with self._lock(f"data:{key}"):
            entry = self._cache.get(key)
            now = time.monotonic()
            if not force and entry is not None and now - entry[0] < self.data_ttl:
                return entry[1]
            payload = await self._get_json(path)
            try:
                value = parser(payload, self.api_base)
            except ValueError as exc:
                raise BuguError(f"布谷工具箱的数据解析失败：{exc}") from exc
            self._cache[key] = (time.monotonic(), value)
            return value

    # ---------------------------------------------------------------- 数据

    async def get_starsea(self, *, force: bool = False) -> StarSeaData:
        return await self._cached("starsea", "/api/starsea", parse_starsea, force=force)

    async def get_recipes(self, *, force: bool = False) -> RecipeBook:
        return await self._cached("recipes", "/api/bootstrap", parse_recipes, force=force)

    async def get_neighbors(self, *, force: bool = False) -> NeighborBook:
        return await self._cached("neighbors", "/api/neighbors", parse_neighbors, force=force)

    async def get_flowers(self, *, force: bool = False) -> FlowerBook:
        return await self._cached("flowers", "/api/flowers", parse_flowers, force=force)

    async def get_furniture(self, *, force: bool = False) -> FurnitureBook:
        return await self._cached("furniture", "/api/furniture", parse_furniture, force=force)

    async def preload_all(self, *, force: bool = False) -> Dict[str, Any]:
        """取得五套数据；force=True 时从源站刷新。"""
        stars, recipes, neighbors, flowers, furniture = await asyncio.gather(
            self.get_starsea(force=force),
            self.get_recipes(force=force),
            self.get_neighbors(force=force),
            self.get_flowers(force=force),
            self.get_furniture(force=force),
        )
        return {
            "starsea": stars,
            "recipes": recipes,
            "neighbors": neighbors,
            "flowers": flowers,
            "furniture": furniture,
        }

    # ---------------------------------------------------------------- 图片

    async def get_image(self, url: str) -> Optional[bytes]:
        """优先读取运行缓存和随包图片；失败返回 ``None`` 让渲染端降级。"""
        if not url:
            return None
        cache = self.image_cache
        if cache is not None:
            cached = cache.read(url)
            if cached is not None:
                return cached
        bundled = ImageCache(BUNDLED_IMAGE_DIR, 0).read(url)
        if bundled is not None:
            return bundled

        async with self._lock(f"image:{url}"):
            if cache is not None:
                cached = cache.read(url)
                if cached is not None:
                    return cached
            if self.api_base == DEFAULT_API_BASE:
                return cache.read(url, ignore_ttl=True) if cache is not None else None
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
        unique = [url for url in dict.fromkeys(urls) if url]
        if not unique:
            return {}
        semaphore = asyncio.Semaphore(max(1, concurrency))

        async def worker(url: str) -> Tuple[str, Optional[bytes]]:
            async with semaphore:
                return url, await self.get_image(url)

        results = await asyncio.gather(*(worker(url) for url in unique))
        return dict(results)
