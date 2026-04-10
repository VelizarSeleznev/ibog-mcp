from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(slots=True)
class BookRecord:
    shelf_uid: int | None
    title: str
    url: str
    isbn: str | None = None
    subjects: str | None = None
    publisher: str | None = None
    media_type: str | None = None
    access_granted_by: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(slots=True)
class NodeRecord:
    book_url: str
    page_id: int
    title: str
    parent_id: int | None
    depth: int
    node_type: str
    path: str
    link: str
    author: str | None = None
    has_children: bool = False
    stats_characters: int | None = None
    stats_words: int | None = None
    stats_quizzes: int | None = None
    stats_videos: int | None = None
    stats_images: int | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(slots=True)
class PageRecord:
    book_url: str
    page_id: int
    title: str
    node_type: str
    path: str
    breadcrumbs: list[str]
    text: str
    headings: list[str]
    glossary_terms: list[str]
    media: list[dict[str, object]]
    external_links: list[str]
    source_status: int | None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
