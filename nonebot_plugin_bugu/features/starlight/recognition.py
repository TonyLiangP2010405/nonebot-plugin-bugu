"""站点截图识别，结果留给用户校对后再发布。"""

from __future__ import annotations

import asyncio
from tempfile import TemporaryFile

import httpx

from ...api import BuguError
from ...config import STARLIGHT_ORIGIN
from .actions import CommunityActions, image_url_allowed
from .catalog import Channel, object_data, objects, plain, record_id


async def recognize(actions: CommunityActions, channel: Channel, raw: str) -> str:
    vegetable = channel.home == "vegetable_price"
    path = "vegetable/recognize" if vegetable else "shop/image-recognize"
    state_key = f"recognition:{channel.home}"
    if raw == "进度":
        job = await actions.get(state_key)
        if not job:
            raise BuguError("还没有从本机器人提交的识图任务")
        response = await actions.client.request("GET", f"{path}/jobs/{record_id(job['id'])}")
        data = object_data(response.get("data"))
        if data.get("status") == "error":
            error = data.get("error")
            return plain(error.get("message")) if isinstance(error, dict) else "识图失败。"
        if data.get("status") != "done":
            return "站点还在识别，请稍后再次查询进度。"
        return recognition_text(channel, object_data(data.get("result")))
    if not actions.images:
        suffix = "，可填「好友」识别好友价格截图" if vegetable else "，可附 4 张商品截图"
        return f"{channel.name} 识图 [附图]{suffix}；提交后用「{channel.name} 识图 进度」看结果。"
    files = await actions.image_files(maximum=1 if vegetable else 4)
    if vegetable:
        if raw not in {"", "个人", "好友"}:
            raise BuguError("菜价截图类型可填 个人 或 好友")
        form = {"mode": "friend" if raw == "好友" else "personal"}
    else:
        form = {"categoryHint": raw[:30]} if raw else {}
        files = [("images", value) for _, value in files]
    response = await actions.client.request(
        "POST", path, params={"async": "1"}, files=files, form=form, timeout=60
    )
    data = object_data(response.get("data"))
    if data.get("jobId"):
        await actions.set(state_key, {"id": record_id(data["jobId"])})
        return f"截图已交给星光小站识别。稍后发送「{channel.name} 识图 进度」取结果。"
    return recognition_text(channel, data)


def recognition_text(channel: Channel, data: dict) -> str:
    if channel.home == "vegetable_price":
        friends = objects(data.get("friends"))
        if friends:
            lines = [
                f"{plain(row.get('name'))} · "
                + " / ".join(plain(price) or "？" for price in row.get("prices", []))
                for row in friends[:15]
            ]
        else:
            lines = [" / ".join(plain(price) or "？" for price in data.get("prices", []))]
    else:
        lines = [
            plain(row.get("matchedName") or row.get("guessName"))
            for row in objects(data.get("items"))[:25]
        ]
    lines = list(filter(None, lines))
    return "\n".join(["星光小站 · 识图结果，请核对后发布", *(lines or ["没有识别出可用内容。"])])


async def recognize_video(actions: CommunityActions, raw: str) -> str:
    path = "shop/video-parse"
    state_key = "recognition:video"
    site = STARLIGHT_ORIGIN + "/submit?type=gelian_shop"
    if raw == "进度":
        job_id = await actions.get(state_key)
        if not job_id:
            raise BuguError("还没有通过本机器人提交的格连视频")
        result = await actions.client.request("GET", f"{path}/{record_id(job_id)}")
        data = object_data(result.get("data"))
        if data.get("status") == "done":
            groups = [
                f"{plain(group.get('friendName')) or '未识别到昵称'} · "
                + "、".join(plain(item, 30) for item in group.get("items", [])[:15])
                for group in objects(data.get("groups"))[:12]
            ]
            return "\n".join(["格连视频识别结果，请核对后发布", *(groups or ["没有识别到商品。"])])
        if data.get("status") == "error":
            return plain(data.get("message")) or "视频识别失败。"
        return "星光小站正在解析视频，请稍后查询进度。"
    if len(actions.videos) != 1 or not image_url_allowed(actions.videos[0]):
        return (
            f"请在同一条命令里附上一段 QQ 视频。适配器无法提供 QQ 视频地址时可在网页上传。\n{site}"
        )
    limit = 500 * 1024 * 1024
    with TemporaryFile() as video:
        async with httpx.AsyncClient(timeout=45, follow_redirects=False) as downloader:
            try:
                async with downloader.stream("GET", actions.videos[0]) as response:
                    response.raise_for_status()
                    media = response.headers.get("content-type", "").split(";")[0].lower()
                    if not media.startswith("video/") and media != "application/octet-stream":
                        raise BuguError("未收到可读取的视频")
                    size = 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > limit:
                            raise BuguError("站点支持的单段视频上限是 500 MB")
                        await asyncio.to_thread(video.write, chunk)
            except httpx.HTTPError as exc:
                raise BuguError(f"QQ 视频下载失败，可在网页上传\n{site}") from exc
        video.seek(0)
        suffix = "mov" if media == "video/quicktime" else "mp4"
        result = await actions.client.request(
            "POST",
            path,
            form={"neighbors": "[]"},
            files=[("video", (f"shop.{suffix}", video, media))],
            timeout=120,
        )
    data = object_data(result.get("data"))
    await actions.set(state_key, record_id(data.get("jobId", "")))
    return "视频已交给星光小站解析。稍后发「商店 视频识别 进度」取结果。"
