"""友邻备忘（``/api/neighbors``）的数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ...values import absolute_url, as_str, clean_text


@dataclass
class NeighborEntry:
    """一条词条：喜爱 / 好感 / 反感 / 关于。"""

    name: str
    icon: str
    detail: str
    ability: str
    ability_text: str


@dataclass
class NeighborProfile:
    origin: str
    origin_icon: str
    birthday: str
    job: str
    intro_title: str
    intro_text: str
    likes: List[NeighborEntry] = field(default_factory=list)
    goodwill: List[NeighborEntry] = field(default_factory=list)
    dislikes: List[NeighborEntry] = field(default_factory=list)
    about: List[NeighborEntry] = field(default_factory=list)

    def section(self, key: str) -> List[NeighborEntry]:
        return {
            "likes": self.likes,
            "goodwill": self.goodwill,
            "dislikes": self.dislikes,
            "about": self.about,
        }.get(key, [])


SECTION_LABELS = {
    "likes": "喜爱",
    "goodwill": "好感",
    "dislikes": "反感",
    "about": "关于",
}


@dataclass
class Neighbor:
    name: str
    portrait: str
    avatar: str
    profile: NeighborProfile
    source_note: str = ""


@dataclass
class NeighborBook:
    neighbors: List[Neighbor]
    icons: Dict[str, str] = field(default_factory=dict)

    def find(self, query: str) -> Optional[Neighbor]:
        text = (query or "").strip()
        if not text:
            return None
        for neighbor in self.neighbors:
            if neighbor.name == text:
                return neighbor
        for neighbor in self.neighbors:
            if text in neighbor.name:
                return neighbor
        return None

    def origins(self) -> List[str]:
        seen: List[str] = []
        for neighbor in self.neighbors:
            origin = neighbor.profile.origin
            if origin and origin not in seen:
                seen.append(origin)
        return seen


def _parse_entries(raw: Any, base: str) -> List[NeighborEntry]:
    entries: List[NeighborEntry] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = clean_text(item.get("name"))
        if not name:
            continue
        entries.append(
            NeighborEntry(
                name=name,
                icon=absolute_url(base, as_str(item.get("icon"))),
                detail=clean_text(item.get("detail")),
                ability=clean_text(item.get("ability")),
                ability_text=clean_text(item.get("abilityText")),
            )
        )
    return entries


def parse_neighbor(raw: Dict[str, Any], base: str) -> Neighbor:
    profile_raw = raw.get("profile") if isinstance(raw.get("profile"), dict) else {}
    profile = NeighborProfile(
        origin=clean_text(profile_raw.get("origin")),
        origin_icon=absolute_url(base, as_str(profile_raw.get("originIcon"))),
        birthday=clean_text(profile_raw.get("birthday")),
        job=clean_text(profile_raw.get("job")),
        intro_title=clean_text(profile_raw.get("introTitle")),
        intro_text=clean_text(profile_raw.get("introText")),
        likes=_parse_entries(profile_raw.get("likes"), base),
        goodwill=_parse_entries(profile_raw.get("goodwill"), base),
        dislikes=_parse_entries(profile_raw.get("dislikes"), base),
        about=_parse_entries(profile_raw.get("about"), base),
    )
    return Neighbor(
        name=clean_text(raw.get("name")),
        portrait=absolute_url(base, as_str(raw.get("portrait"))),
        avatar=absolute_url(base, as_str(raw.get("avatar"))),
        profile=profile,
        source_note=clean_text(raw.get("sourceNote")),
    )


def parse_neighbors(payload: Dict[str, Any], base: str) -> NeighborBook:
    if not isinstance(payload, dict):
        raise ValueError("接口返回的不是 JSON 对象")
    raw_list = payload.get("neighbors")
    if not isinstance(raw_list, list) or not raw_list:
        raise ValueError("接口没有返回任何友邻")

    icons = {
        as_str(key): absolute_url(base, as_str(value))
        for key, value in (payload.get("icons") or {}).items()
        if isinstance(value, str)
    }
    neighbors = [parse_neighbor(item, base) for item in raw_list if isinstance(item, dict)]
    return NeighborBook(neighbors=neighbors, icons=icons)
