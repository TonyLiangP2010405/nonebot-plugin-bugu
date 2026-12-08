import json
from pathlib import Path

from PIL import Image

from nonebot_plugin_bugu.api import BUNDLED_IMAGE_DIR, ImageCache

ROOT = Path(__file__).parents[1]
CATALOG = ROOT / "nonebot_plugin_bugu/catalog"


def collect_urls(value, urls) -> None:
    if isinstance(value, dict):
        for item in value.values():
            collect_urls(item, urls)
    elif isinstance(value, list):
        for item in value:
            collect_urls(item, urls)
    elif (
        isinstance(value, str)
        and value.startswith(("https://", "http://"))
        and Path(value.split("?", 1)[0]).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    ):
        urls.add(value)


def test_every_snapshot_asset_is_bundled_and_decodable() -> None:
    urls = set()
    for path in CATALOG.glob("offline_*.json"):
        collect_urls(json.loads(path.read_text(encoding="utf-8")), urls)
    assert len(urls) > 1300

    cache = ImageCache(BUNDLED_IMAGE_DIR, 0)
    expected = {cache.path_for(url).resolve() for url in urls}
    actual = {path.resolve() for path in BUNDLED_IMAGE_DIR.rglob("*") if path.is_file()}
    assert actual == expected

    for url in urls:
        path = cache.path_for(url)
        with Image.open(path) as image:
            image.load()
            assert image.width > 0 and image.height > 0, url


def test_preserved_seed_provenance_is_explicit() -> None:
    payload = json.loads((CATALOG / "offline_starsea.json").read_text(encoding="utf-8"))
    preserved = [item for item in payload["species"] if item.get("preserved")]
    assert len(preserved) == 15
    assert all(item["kind"] == "种子" for item in preserved)
