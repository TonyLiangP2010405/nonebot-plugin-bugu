import json
from pathlib import Path

import httpx
import pytest
from nonebot.adapters.onebot.v11 import ActionFailed, Message, MessageSegment

from nonebot_plugin_bugu.api import BuguError
from nonebot_plugin_bugu.config import Config
from nonebot_plugin_bugu.features.starlight import commands
from nonebot_plugin_bugu.features.starlight.actions import CommunityActions, image_url_allowed
from nonebot_plugin_bugu.features.starlight.api import StarlightClient
from nonebot_plugin_bugu.features.starlight.state import StarlightState
from nonebot_plugin_bugu.features.starlight.subscriptions import Subscriptions


@pytest.fixture
def service(tmp_path: Path):
    clients = []

    def factory(handler, ttl=30):
        def transport(req):
            assert req.url.host == "xbgd.sanha2333.cn"
            result = handler(req)
            if isinstance(result, httpx.Response):
                return result
            return httpx.Response(200, json={"success": True, "data": result})

        client = StarlightClient(5, ttl, transport=httpx.MockTransport(transport))
        clients.append(client)
        return CommunityActions(
            client, StarlightState(tmp_path / "community.sqlite3"), "10000:123456"
        )

    return factory, clients


@pytest.fixture(autouse=True)
async def close_clients(service):
    yield
    for client in service[1]:
        await client.aclose()


@pytest.mark.parametrize(
    ("command", "path", "param", "value", "key", "row"),
    [
        (
            "菜价 辣椒",
            "tickets",
            "crop",
            "辣椒",
            "tickets",
            {"related_name": "辣椒", "related_value": 24},
        ),
        ("商店 茶杯", "shop/shop/items", "search", "茶杯", "items", {"item_name": "茶杯"}),
        ("寄售 茶杯", "shop/consignment/items", "search", "茶杯", "items", {"item_name": "茶杯"}),
        ("求购 茶杯", "shop/wanted/items", "search", "茶杯", "items", {"item_name": "茶杯"}),
        ("特色花卉 铃兰", "featured-flowers", "flower", "铃兰", "items", {"flower": "铃兰"}),
        ("互助 铜锭", "tickets", "keyword", "铜锭", "items", {"title": "铜锭"}),
        ("好友 钓鱼", "tickets", "type", "friend_request", "tickets", {"title": "钓鱼"}),
        ("活动 进行中", "activities", "phase", "ongoing", "items", {"title": "活动"}),
        ("星球分享 100000001", "planet-share", "uid", "100000001", "items", {"title": "星球"}),
        ("蓝图 实用", "blueprints", "category", "utility", "items", {"title": "长椅"}),
        ("邀请码 好星友", "invites", "activity", "team_up", "items", {"title": "邀请"}),
        ("组队 飞行棋", "team-up", "game", "飞行棋", "items", {"title": "飞行棋"}),
        ("站点公告", "announcements", "limit", "5", "items", {"title": "公告"}),
        ("排行", "rankings", "limit", "5", "rankings", {"item_name": "草鱼"}),
    ],
)
async def test_channel_parameter_and_cache(service, command, path, param, value, key, row):
    calls = []

    def site(req):
        calls.append(req)
        assert req.method == "GET" and req.url.path == f"/api/{path}"
        assert req.url.params[param] == value and req.url.params["page"] == "2"
        return {key: [row], "pagination": {"totalPages": 3}}

    actions = service[0](site)
    first = await commands.dispatch(actions, f"{command} 页:2", private=True)
    assert "第 2 / 3 页" in first and next(iter(row.values())) in first
    assert await commands.dispatch(actions, f"{command} 页:2", private=True) == first
    assert len(calls) == 1


async def test_details_flows_extract_responses_and_store_private_history(service):
    def site(req):
        if req.url.path == "/api/tickets/post-1":
            return {
                "ticket": {
                    "id": "post-1",
                    "type": "qa_help",
                    "title": "怎么钓鱼",
                    "content": "问题",
                },
                "additional": {"answers": [{"author_name": "好友", "content": "使用钓竿"}]},
            }
        if req.url.path == "/api/rankings/creatures":
            return {"鱼类": [{"id": "fish-1", "name": "草鱼"}]}
        if req.url.path == "/api/rankings/creature/fish-1":
            assert req.url.params["sort"] == "captures"
            return {
                "items": [
                    {"id": "size-1", "item_name": "草鱼", "size_value": 72, "capture_count": 12}
                ]
            }
        raise AssertionError(req.url.path)

    actions = service[0](site)
    detail = await commands.dispatch(actions, "星谷互助 详情 post-1", private=False)
    assert "使用钓竿" in detail and "/ticket/post-1" in detail
    assert "请私聊" in await commands.dispatch(actions, "历史", private=False)
    assert "post-1" in await commands.dispatch(actions, "历史", private=True)
    rank = await commands.dispatch(actions, "排行 草鱼 排序:次数", private=True)
    assert "捕获次数排行" in rank and "捕获 12 次" in rank


async def test_publish_market_and_owner_isolation(service):
    requests = []

    def site(req):
        payload = json.loads(req.content)
        requests.append(req.url.path)
        if req.url.path == "/api/shop/shop/items/batch":
            assert req.method == "POST"
            assert payload["itemNames"] == ["花窗", "雕花柜"]
            assert payload["starCode"] == "A1B2C3D4" and payload["authorUid"] == "100000001"
            return {
                "items": [
                    {"id": "shop-1", "ownerToken": "secret"},
                    {"id": "shop-2", "ownerToken": "secret-2"},
                ]
            }
        assert req.url.path == "/api/shop/shop/items/shop-1/close"
        assert payload == {"ownerToken": "secret"}
        return {}

    actions = service[0](site)
    assert "请私聊" in await commands.dispatch(actions, "绑定 100000001 A1B2C3D4", private=False)
    await commands.dispatch(actions, "绑定 100000001 A1B2C3D4 星友", private=True)
    created = await commands.dispatch(actions, "商店 发布 花窗 | 雕花柜", private=False)
    assert "shop-1" in created and "shop-2" in created and "secret" not in created
    other = CommunityActions(actions.client, actions.state, "10000:other")
    with pytest.raises(BuguError, match="凭证"):
        await commands.dispatch(other, "商店 关单 shop-1", private=True)
    assert len(requests) == 1
    await commands.dispatch(actions, "商店 关单 shop-1", private=True)
    posts = await commands.dispatch(actions, "我的", private=True)
    assert "shop-1" not in posts and "shop-2" in posts


async def test_team_exit_uses_original_join_identity(service):
    def site(req):
        data = json.loads(req.content)
        if req.url.path.endswith("/join"):
            assert data == {"uid": "100000001", "nickname": "星友"}
            return {"joinToken": "join-secret"}
        assert req.url.path == "/api/team-up/team-1/leave"
        assert data == {"uid": "100000001", "joinToken": "join-secret"}
        return {}

    actions = service[0](site)
    await commands.dispatch(actions, "绑定 100000001 - 星友", private=True)
    await commands.dispatch(actions, "组队 加入 team-1", private=False)
    await commands.dispatch(actions, "绑定 100000002 - 星友", private=True)
    await commands.dispatch(actions, "组队 退出 team-1", private=False)
    with pytest.raises(BuguError, match="加入"):
        await commands.dispatch(actions, "组队 退出 team-1", private=False)


async def test_subscription_tokens_persist_and_push_deduplicates(service):
    token = None

    def site(req):
        nonlocal token
        if req.method == "POST":
            body = json.loads(req.content)
            assert req.url.path == "/api/subscriptions"
            assert body["type"] == "vegetable_price" and body["operator"] == "gt"
            assert body["scheduleTimes"] == ["12:00", "20:00"]
            token = body["clientToken"]
            return {}
        assert req.url.path == "/api/subscriptions/notifications"
        assert req.url.params["clientToken"] == token
        return {"notifications": [{"id": "notice-1", "title": "价格到了", "isRead": False}]}

    actions = service[0](site)
    await commands.dispatch(actions, "订阅 菜价 辣椒 > 20 20:00,12:00", private=True)
    subs = Subscriptions(actions)
    rows = await subs.pending_push()
    assert len(rows) == 1
    await subs.record_push(rows)
    resumed = CommunityActions(actions.client, StarlightState(actions.state.path), actions.account)
    assert await Subscriptions(resumed).pending_push() == []


async def test_rate_limit_and_unverified_write_are_not_retried(service):
    requests = []

    def site(req):
        requests.append(req.method)
        return httpx.Response(429 if req.method == "GET" else 503)

    actions = service[0](site)
    with pytest.raises(BuguError, match="频繁"):
        await commands.dispatch(actions, "菜价", private=True)
    with pytest.raises(BuguError, match="核对"):
        await actions.client.request("POST", "tickets", body={})
    assert requests == ["GET", "POST"]


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://multimedia.nt.qq.com.cn/download?file=x", True),
        ("https://gchat.qpic.cn:443/picture", True),
        ("https://gchat.qpic.cn:444/picture", False),
        ("http://gchat.qpic.cn/picture", False),
        ("https://gchat.qpic.cn@127.0.0.1/picture", False),
        ("https://gchat.qpic.cn.example.test/picture", False),
    ],
)
def test_attachment_origin(url, allowed):
    assert image_url_allowed(url) is allowed


@pytest.mark.parametrize("option", ["", " --文字"])
async def test_quick_command_sends_external_content_as_text(
    app, make_event, service, monkeypatch, option
):
    def site(req):
        assert req.url.params["search"] == "木柜"
        return {"items": [{"id": "s1", "item_name": "[CQ:at,qq=all]木柜"}]}

    actions = service[0](site)
    monkeypatch.setattr(commands, "state", lambda: actions.state)
    monkeypatch.setattr(commands, "client", lambda: actions.client)
    monkeypatch.setattr(commands, "get_config", lambda: Config(bugu_image_enabled=bool(option)))
    expected = await commands.dispatch(actions, "商店 木柜", private=True)
    assert "[CQ:at,qq=all]" in expected
    async with app.test_matcher(commands.quick_matchers["商店"]) as ctx:
        bot = ctx.create_bot()
        event = make_event(f"/商店 木柜{option}")
        ctx.receive_event(bot, event)
        ctx.should_call_send(event, Message(MessageSegment.text(expected)), None)


async def test_miyoushe_verification_preserves_ownership(service):
    def site(req):
        if req.url.path == "/api/tickets/pending":
            body = json.loads(req.content)
            assert body["type"] == "qa_help" and body["miyoushePostId"] == "12345678"
            return {"pendingId": "pending-1", "code": "ABCD", "ownerToken": "private"}
        if req.url.path == "/api/tickets/pending/pending-1/check":
            return {"status": "published", "ticketId": "public-1"}
        assert req.url.path == "/api/tickets/public-1" and req.method == "DELETE"
        assert json.loads(req.content) == {"ownerToken": "private"}
        return {}

    actions = service[0](site)
    await commands.dispatch(actions, "绑定 100000001 - 星友", private=True)
    pending = await commands.dispatch(actions, "互助 发布 12345678", private=True)
    assert "ABCD" in pending and "private" not in pending
    public = await commands.dispatch(actions, "互助 查发布 pending-1", private=True)
    assert "public-1" in public
    posts = await commands.dispatch(actions, "我的", private=True)
    assert "public-1" in posts and "pending-1" not in posts
    await commands.dispatch(actions, "互助 撤回 public-1", private=True)


async def test_recognition_tracks_jobs_without_posting_listings(service, monkeypatch):
    def site(req):
        if req.url.path == "/api/shop/image-recognize":
            assert req.method == "POST" and req.url.params["async"] == "1"
            assert b'name="images"' in req.content
            return {"jobId": "ocr-1"}
        assert req.url.path == "/api/shop/image-recognize/jobs/ocr-1"
        assert req.method == "GET"
        return {"status": "done", "result": {"items": [{"matchedName": "花窗"}]}}

    actions = service[0](site)
    actions.images = ["mocked"]

    async def image_files(**kwargs):
        return [("image", ("image.png", b"image content", "image/png"))]

    monkeypatch.setattr(actions, "image_files", image_files)
    assert "识图 进度" in await commands.dispatch(actions, "商店 识图", private=False)
    answer = await commands.dispatch(actions, "商店 识图 进度", private=False)
    assert "花窗" in answer and "核对后发布" in answer


async def test_ai_context_isolated_between_chat_sessions(service):
    history_lengths = []

    def site(req):
        assert req.url.path == "/api/ai-qa/chat"
        history_lengths.append(len(json.loads(req.content)["history"]))
        return {"answer": "这个问题可以查图鉴", "conversationId": "ai-1"}

    actions = service[0](site)
    assert "AI 生成" in await commands.dispatch(actions, "问答 这个怎么钓", private=True)
    group = CommunityActions(actions.client, actions.state, actions.account, chat="group_123")
    await commands.dispatch(group, "问答 有什么鱼", private=False)
    await commands.dispatch(actions, "问答 能继续说吗", private=True)
    assert history_lengths == [0, 0, 2]


@pytest.fixture
def starlight_fonts(monkeypatch):
    from nonebot_plugin_bugu.fonts import FontError, resolve_fonts

    try:
        fonts = resolve_fonts()
    except FontError as exc:
        pytest.skip(f"没有可用的中文字体：{exc}")
    monkeypatch.setattr(commands, "get_fonts", lambda config: fonts)
    return fonts


async def test_quick_command_replies_with_a_card_and_copy_fields(
    app, make_event, service, monkeypatch, starlight_fonts
):
    def site(req):
        assert req.url.params["search"] == "木柜"
        return {
            "items": [
                {"id": "s1", "item_name": "红木柜", "star_code": "A1B2C3D4", "price": 650},
                {"id": "s2", "item_name": "白木柜", "star_code": "E5F6G7H8", "price": 580},
            ],
            "pagination": {"totalPages": 12},
        }

    actions = service[0](site)
    config = Config()
    monkeypatch.setattr(commands, "state", lambda: actions.state)
    monkeypatch.setattr(commands, "client", lambda: actions.client)
    monkeypatch.setattr(commands, "get_config", lambda: config)
    text = await commands.dispatch(actions, "商店 木柜", private=True)
    card, copy = await commands.reply_messages(text, "商店 木柜", config)
    assert [segment.type for segment in card] == ["image"]
    assert [segment.type for segment in copy] == ["text"]
    assert "1. 星空码 A1B2C3D4 · 编号 s1" in copy.extract_plain_text()
    assert "2. 星空码 E5F6G7H8 · 编号 s2" in copy.extract_plain_text()
    assert "650" not in copy.extract_plain_text()
    async with app.test_matcher(commands.quick_matchers["商店"]) as ctx:
        bot = ctx.create_bot()
        event = make_event("/商店 木柜")
        ctx.receive_event(bot, event)
        ctx.should_call_send(event, card, None)
        ctx.should_call_send(event, copy, None)


async def test_detail_preview_and_clickable_links(service, starlight_fonts):
    from io import BytesIO

    from PIL import Image

    png = BytesIO()
    Image.new("RGB", (64, 48), (231, 163, 57)).save(png, format="PNG")

    preview = "/uploads/blueprint.png"
    calls = []

    def site(req):
        calls.append(req.url.path)
        if req.url.path == preview:
            return httpx.Response(
                200, content=png.getvalue(), headers={"Content-Type": "image/png"}
            )
        assert req.url.path == "/api/blueprints/blueprint-1"
        return {
            "id": "blueprint-1",
            "title": "星球码头",
            "blueprintCode": "CN-ABC123",
            "imageUrl": preview,
            "category": "building",
        }

    actions = service[0](site)
    command = "蓝图 详情 blueprint-1"
    text = await commands.dispatch(actions, command, private=True)
    card, copy = await commands.reply_messages(text, command, Config(), site=actions.client)
    assert calls == ["/api/blueprints/blueprint-1", preview]
    assert card[0].type == "image"
    assert "蓝图码 CN-ABC123" in copy.extract_plain_text()
    assert f"https://xbgd.sanha2333.cn{preview}" in copy.extract_plain_text()
    _, code = await commands.reply_messages("CN-ABC123", "蓝图 复制 blueprint-1", Config())
    assert code.extract_plain_text() == "CN-ABC123"


async def test_help_card_and_render_failure_fallback(monkeypatch, starlight_fonts):
    text = commands.help_text()
    assert (await commands.reply_messages(text, "", Config()))[0][0].type == "image"

    async def no_image(*args, **kwargs):
        return None

    monkeypatch.setattr(commands, "render_card", no_image)
    (message,) = await commands.reply_messages(text, "", Config())
    assert [segment.type for segment in message] == ["text"]
    assert message.extract_plain_text() == text


async def test_adapter_image_rejection_falls_back_to_complete_text(starlight_fonts):
    text = "星光小站 · 社区动态\n这是完整内容\nhttps://xbgd.sanha2333.cn/"
    messages = await commands.reply_messages(text, "首页", Config())
    received = []

    async def send(*, message):
        if message[0].type == "image":
            raise ActionFailed(message="upload rejected")
        received.append(message.extract_plain_text())

    await commands.send_reply(send, messages, text)
    assert received == [text]


def test_long_reply_uses_bounded_images(starlight_fonts):
    from io import BytesIO

    from PIL import Image

    from nonebot_plugin_bugu.features.cards import render_cards
    from nonebot_plugin_bugu.features.starlight.render import card_content

    text = "星谷问答助手 · AI 生成\n" + "\n".join(
        f"第 {i} 步说明，星布谷地图鉴可以查询常见的游戏问题。" for i in range(75)
    )
    content = card_content(text, "问答")
    assert len(content.sections[0].lines) == 75
    cards = render_cards(content, fonts=starlight_fonts)
    assert 1 < len(cards) < 6
    for png in cards:
        with Image.open(BytesIO(png)) as image:
            assert image.width == 1000
            assert image.height <= 1510


async def test_vegetable_price_uses_matching_bundled_crop_icon(service, starlight_fonts):
    from base64 import b64decode

    from nonebot_plugin_bugu.features.artwork import load_bundled_artwork
    from nonebot_plugin_bugu.features.cards import render_cards
    from nonebot_plugin_bugu.features.starlight.render import SOURCE, card_content

    def site(req):
        assert req.url.path == "/api/tickets"
        assert req.url.params["crop"] == "辣椒"
        return {
            "items": [{"id": "price-1", "related_name": "辣椒", "related_value": 24}],
            "pagination": {"totalPages": 1},
        }

    actions = service[0](site)
    command = "菜价 辣椒"
    text = await commands.dispatch(actions, command, private=True)
    card, copy = await commands.reply_messages(text, command, Config(), site=actions.client)
    assert card[0].type == "image"
    actual = b64decode(card[0].data["file"].removeprefix("base64://"))
    content = card_content(text, "今日菜价", artwork_kinds=("作物",))
    icons = load_bundled_artwork([content.sections[0].icon_url])
    render = {
        "fonts": starlight_fonts,
        "source": SOURCE,
        "badge": "星光小站",
        "hint": "翻页加 页:数字",
    }
    assert icons
    assert actual == render_cards(content, images=icons, **render)[0]
    assert actual != render_cards(content, **render)[0]
    assert "编号 price-1" in copy.extract_plain_text()

    unknown = card_content(text.replace("辣椒", "未知作物"), "今日菜价", artwork_kinds=("作物",))
    assert not unknown.sections[0].icon_url


@pytest.mark.parametrize(
    ("command", "endpoint", "row", "kind", "name"),
    [
        ("商店", "shop/shop/items", {"item_name": "黄白台式电脑"}, "家具", "黄白台式电脑"),
        ("寄售", "shop/consignment/items", {"item_name": "竹子"}, "作物", "竹子"),
        ("求购", "shop/wanted/items", {"item_name": "黄百合"}, "花卉", "黄百合"),
        ("特色花卉", "featured-flowers", {"flower": "黄百合"}, "花卉", "黄百合"),
        ("排行", "rankings", {"item_name": "三色锦鲤"}, "物种", "三色锦鲤"),
    ],
)
async def test_starlight_catalog_types_use_exact_game_art(
    service, starlight_fonts, command, endpoint, row, kind, name
):
    from base64 import b64decode

    from nonebot_plugin_bugu.features.artwork import find_artwork, load_bundled_artwork
    from nonebot_plugin_bugu.features.cards import render_cards
    from nonebot_plugin_bugu.features.starlight.render import SOURCE, card_content

    def site(req):
        assert req.url.path == f"/api/{endpoint}"
        return {"items": [{"id": "listing-1", "star_code": "A1B2C3D4", **row}]}

    actions = service[0](site)
    text = await commands.dispatch(actions, command, private=True)
    card, copy = await commands.reply_messages(text, command, Config(), site=actions.client)
    content = card_content(text, command, artwork_kinds=(kind,))
    icon = find_artwork(name, (kind,))
    assert icon and content.sections[0].icon_url == icon
    expected = render_cards(
        content,
        fonts=starlight_fonts,
        images=load_bundled_artwork([icon]),
        source=SOURCE,
        badge="星光小站",
        hint="翻页加 页:数字",
    )
    assert b64decode(card[0].data["file"].removeprefix("base64://")) == expected[0]
    assert "编号 listing-1" in copy.extract_plain_text()


async def test_starlight_attached_list_cover(service, starlight_fonts):
    from base64 import b64decode
    from io import BytesIO

    from PIL import Image

    from nonebot_plugin_bugu.features.cards import render_cards
    from nonebot_plugin_bugu.features.starlight.render import SOURCE, card_content

    photo = BytesIO()
    Image.new("RGB", (180, 90), (231, 163, 57)).save(photo, format="PNG")
    requested = []

    def site(req):
        requested.append(req.url.path)
        if req.url.path == "/uploads/blueprint.png":
            return httpx.Response(
                200, content=photo.getvalue(), headers={"Content-Type": "image/png"}
            )
        assert req.url.path == "/api/blueprints"
        return {
            "items": [{"id": "share-1", "title": "星球码头", "imageUrl": "/uploads/blueprint.png"}]
        }

    actions = service[0](site)
    text = await commands.dispatch(actions, "蓝图", private=True)
    card, copy = await commands.reply_messages(text, "蓝图", Config(), site=actions.client)
    assert requested == ["/api/blueprints", "/uploads/blueprint.png"]
    content = card_content(text, "星蓝图")
    preview = content.sections[0].thumbnail_url
    expected = render_cards(
        content,
        fonts=starlight_fonts,
        images={preview: photo.getvalue()},
        source=SOURCE,
        badge="星光小站",
        hint="翻页加 页:数字",
    )
    assert b64decode(card[0].data["file"].removeprefix("base64://")) == expected[0]
    assert "/uploads/blueprint.png" not in copy.extract_plain_text()
