from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ibog_mcp.models import BookRecord, NodeRecord, PageRecord


def normalize_book(raw: dict[str, Any]) -> BookRecord:
    return BookRecord(
        shelf_uid=raw.get("uid"),
        title=raw["title"],
        url=raw["url"],
        isbn=raw.get("isbn"),
        subjects=raw.get("subjects"),
        publisher=_first_or_none(raw.get("publishers")),
        media_type=raw.get("mediaType"),
        access_granted_by=list(raw.get("accessGrantedBy", [])),
    )


def flatten_navigation(book_url: str, payload: dict[str, Any]) -> list[NodeRecord]:
    stats_by_page = payload.get("pagetreedata", {}).get("amountOfTextByPages", {})
    records: list[NodeRecord] = []
    for root in payload.get("navigation", []):
        _walk_navigation(
            book_url=book_url,
            node=root,
            parent_id=None,
            depth=0,
            ancestors=[],
            stats_by_page=stats_by_page,
            out=records,
        )
    return records


def _walk_navigation(
    book_url: str,
    node: dict[str, Any],
    parent_id: int | None,
    depth: int,
    ancestors: list[str],
    stats_by_page: dict[str, Any],
    out: list[NodeRecord],
) -> None:
    title = (node.get("linktext") or node.get("title") or "").strip()
    if not title:
        return
    page_id = int(node["uid"])
    path_parts = [*ancestors, title]
    stats = stats_by_page.get(str(page_id), {})
    record = NodeRecord(
        book_url=book_url,
        page_id=page_id,
        title=title,
        parent_id=parent_id,
        depth=depth,
        node_type=infer_node_type(title=title, link=node.get("link", ""), parent_title=ancestors[-1] if ancestors else None),
        path=" > ".join(path_parts),
        link=normalize_relative_link(book_url, node.get("link", f"/?id={page_id}")),
        author=(node.get("author") or "").strip() or None,
        has_children=bool(node.get("children")),
        stats_characters=_int_or_none(stats.get("characters")),
        stats_words=_int_or_none(stats.get("words")),
        stats_quizzes=_int_or_none(stats.get("quizzes")),
        stats_videos=_int_or_none(stats.get("videos")),
        stats_images=_int_or_none(stats.get("images")),
    )
    out.append(record)
    for child in node.get("children", []):
        _walk_navigation(
            book_url=book_url,
            node=child,
            parent_id=page_id,
            depth=depth + 1,
            ancestors=path_parts,
            stats_by_page=stats_by_page,
            out=out,
        )


def infer_node_type(title: str, link: str, parent_title: str | None) -> str:
    lowered = title.lower()
    if "selvevaluering" in lowered:
        return "self_evaluation"
    if lowered.startswith("opgaver"):
        return "exercise"
    if lowered.startswith("ordforklaringer"):
        return "glossary"
    if lowered.startswith("materialer"):
        return "material_index"
    if lowered.startswith("animationer"):
        return "animation_index"
    if lowered.startswith("podcasts"):
        return "podcast_index"
    if lowered.startswith("temaer"):
        return "theme_index"
    if lowered.startswith("om"):
        return "about"
    if "material-list" in link:
        return "material_index_item"
    if re.match(r"^\d+(\.\d+)*\s", title):
        return "section"
    if parent_title and re.match(r"^\d+(\.\d+)*\s", parent_title):
        return "content_page"
    return "page"


def page_record_from_payload(book_url: str, payload: dict[str, Any]) -> PageRecord:
    page = payload.get("page", {})
    title = page.get("title") or page.get("meta", {}).get("title") or "Untitled"
    page_id = int(page["id"])
    node_type = infer_node_type(title=title, link=f"/?id={page_id}", parent_title=None)
    breadcrumbs = [crumb.get("title", "").strip() for crumb in page.get("breadcrumbs", []) if crumb.get("title")]
    content = payload.get("content", {})
    text_parts: list[str] = []
    headings: list[str] = []
    glossary_terms: set[str] = set()
    media: list[dict[str, object]] = []
    external_links: set[str] = set()

    for blocks in content.values():
        if not isinstance(blocks, list):
            continue
        for block in blocks:
            normalized = _normalize_content_block(block, book_url)
            text_parts.extend(normalized["text_parts"])
            headings.extend(normalized["headings"])
            glossary_terms.update(normalized["glossary_terms"])
            media.extend(normalized["media"])
            external_links.update(normalized["external_links"])

    deduped_text = "\n\n".join(part for part in _dedupe_preserve_order(text_parts) if part)
    path = " > ".join([*breadcrumbs, title]) if breadcrumbs else title
    return PageRecord(
        book_url=book_url,
        page_id=page_id,
        title=title,
        node_type=node_type,
        path=path,
        breadcrumbs=breadcrumbs,
        text=deduped_text,
        headings=_dedupe_preserve_order(headings),
        glossary_terms=sorted(glossary_terms),
        media=media,
        external_links=sorted(external_links),
        source_status=payload.get("status"),
    )


def _normalize_content_block(block: dict[str, Any], book_url: str) -> dict[str, Any]:
    content = block.get("content", {})
    text_parts: list[str] = []
    headings: list[str] = []
    glossary_terms: set[str] = set()
    media: list[dict[str, object]] = []
    external_links: set[str] = set()

    for field_name in ("header", "subheader", "bodytext"):
        value = content.get(field_name)
        if value:
            html = str(value)
            headings.extend(_extract_headings(html) if field_name != "bodytext" else [])
            text_parts.extend(_html_to_text_parts(html))
            glossary_terms.update(_extract_glossary_terms(html))
            external_links.update(_extract_links(html, book_url))

    gallery = content.get("gallery", {})
    rows = gallery.get("rows", {})
    iterable_rows = rows.values() if isinstance(rows, dict) else rows
    for row in iterable_rows:
        if not isinstance(row, dict):
            continue
        columns = row.get("columns", {})
        iterable_columns = columns.values() if isinstance(columns, dict) else columns
        for column in iterable_columns:
            if not isinstance(column, dict):
                continue
            public_url = column.get("publicUrl")
            properties = column.get("properties", {})
            description = properties.get("description")
            caption = properties.get("caption")
            title = properties.get("title")
            if description:
                text_parts.extend(_html_to_text_parts(str(description)))
                glossary_terms.update(_extract_glossary_terms(str(description)))
                external_links.update(_extract_links(str(description), book_url))
            if caption:
                text_parts.extend(_html_to_text_parts(str(caption)))
            if title:
                headings.append(str(title))
            if public_url:
                media.append(
                    {
                        "url": public_url,
                        "title": title or "",
                        "caption": _collapse_whitespace(_html_to_text(str(caption))) if caption else "",
                        "description": _collapse_whitespace(_html_to_text(str(description))) if description else "",
                    }
                )

    return {
        "text_parts": text_parts,
        "headings": headings,
        "glossary_terms": glossary_terms,
        "media": media,
        "external_links": external_links,
    }


def extract_page_text(payload: dict[str, Any]) -> str:
    return page_record_from_payload("", payload).text


def summarize_match_context(page: PageRecord, query: str, window: int = 250) -> str:
    lowered = page.text.lower()
    idx = lowered.find(query.lower())
    if idx == -1:
        return page.text[:window].strip()
    start = max(0, idx - window // 2)
    end = min(len(page.text), idx + window // 2)
    return page.text[start:end].strip()


def normalize_relative_link(book_url: str, link: str) -> str:
    return urljoin(book_url, link)


def _html_to_text_parts(html: str) -> list[str]:
    text = _html_to_text(html)
    if not text:
        return []
    return [segment for segment in (part.strip() for part in text.split("\n\n")) if segment]


def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return _collapse_whitespace(soup.get_text("\n", strip=True))


def _extract_headings(html: str) -> list[str]:
    text = _collapse_whitespace(_html_to_text(html))
    return [text] if text else []


def _extract_glossary_terms(html: str) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    return {el.get("title", "").strip() for el in soup.select(".glossary-term[title]") if el.get("title")}


def _extract_links(html: str, base_url: str) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    links: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        links.add(urljoin(base_url, anchor["href"]))
    return links


def _collapse_whitespace(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _first_or_none(values: Any) -> str | None:
    if not values:
        return None
    if isinstance(values, list):
        for value in values:
            if value:
                return str(value)
        return None
    return str(values)


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def dump_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)
