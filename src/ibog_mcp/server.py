from __future__ import annotations

from collections import Counter
from html import escape
import os
from pathlib import Path
import re
import subprocess
from typing import Any

from mcp.server.fastmcp import FastMCP

from ibog_mcp.client import IbogClient
from ibog_mcp.config import Settings
from ibog_mcp.models import BookRecord
from ibog_mcp.normalize import (
    flatten_navigation,
    normalize_book,
    page_record_from_payload,
    summarize_match_context,
)
from ibog_mcp.store import CacheStore


settings = Settings.from_env()
store = CacheStore(settings.cache_db)
client = IbogClient(settings)
mcp = FastMCP(
    "ibog-mcp",
    instructions=(
        "Use this server to browse iBog/Systime books via structured APIs. "
        "Prefer hierarchy-aware navigation and retrieval over broad summarization."
    ),
)

STUDY_STOPWORDS = {
    "der",
    "er",
    "det",
    "de",
    "i",
    "på",
    "og",
    "omhandler",
    "testen",
    "testen",
    "lektioner",
    "lektion",
    "lektionen",
    "får",
    "som",
    "jeg",
    "her",
    "ud",
    "med",
    "til",
    "for",
    "en",
    "et",
    "vi",
    "vil",
    "bliver",
    "den",
    "disse",
    "skal",
    "kunne",
    "være",
    "har",
    "får",
    "også",
    "test",
    "øvetest",
    "lægger",
}


def _resolve_book(ref: str) -> dict[str, object]:
    book = store.get_book_by_ref(ref)
    if book:
        return book
    refreshed = refresh_shelf()
    book = store.get_book_by_ref(ref)
    if book:
        return book
    raise ValueError(f"Book not found for ref={ref!r}. Shelf refresh indexed {refreshed['count']} books.")


def _ensure_book_structure(book_ref: str) -> dict[str, object]:
    book = _resolve_book(book_ref)
    existing = store.list_nodes(str(book["url"]), limit=1)
    if existing:
        return book
    payload = client.fetch_book_root(str(book["url"]))
    nodes = flatten_navigation(str(book["url"]), payload)
    store.replace_nodes(str(book["url"]), nodes)
    return book


def _all_nodes(book_url: str) -> list[dict[str, object]]:
    return store.list_nodes(book_url, limit=10000)


def _ensure_page(book_url: str, page_id: int) -> dict[str, object]:
    cached = store.get_page(book_url, page_id)
    if cached:
        return cached
    payload = client.fetch_page_payload(book_url, page_id)
    page_meta = payload.get("page", {})
    if "id" not in page_meta:
        node = store.get_node(book_url, page_id)
        if not node:
            raise ValueError(f"Page payload for {book_url}#{page_id} did not contain page metadata.")
        fallback = {
            "book_url": book_url,
            "page_id": page_id,
            "title": str(node["title"]),
            "node_type": str(node["node_type"]),
            "path": str(node["path"]),
            "breadcrumbs": [],
            "text": "",
            "headings": [],
            "glossary_terms": [],
            "media": [],
            "external_links": [],
            "source_status": payload.get("status"),
        }
        from ibog_mcp.models import PageRecord

        store.upsert_page(PageRecord(**fallback))
        return store.get_page(book_url, page_id) or fallback
    page = page_record_from_payload(book_url, payload)
    store.upsert_page(page)
    return store.get_page(book_url, page_id) or page.to_dict()


def refresh_shelf() -> dict[str, Any]:
    books = [normalize_book(raw) for raw in client.fetch_shelf_books()]
    store.upsert_books(books)
    return {"count": len(books)}


def _sanitize_fts_query(query: str) -> str:
    tokens = [token for token in _tokenize(query) if len(token) > 1]
    return " OR ".join(tokens[:8]) if tokens else query


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ÿ0-9]+", text.lower())


def _extract_keywords(text: str) -> list[str]:
    tokens = [token for token in _tokenize(text) if len(token) > 2 and token not in STUDY_STOPWORDS]
    counts = Counter(tokens)
    return [token for token, _ in counts.most_common(10)]


def _extract_phrases(text: str) -> list[str]:
    parts = re.split(r"[,.:\n]", text)
    phrases: list[str] = []
    for part in parts:
        cleaned = part.strip()
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered.startswith("testen omhandler"):
            cleaned = cleaned[len("Testen omhandler") :].strip()
        if lowered.startswith("testen handler om"):
            cleaned = cleaned[len("Testen handler om") :].strip()
        for subpart in re.split(r"\s+og\s+", cleaned, flags=re.IGNORECASE):
            subpart = subpart.strip(" .")
            token_count = len(_tokenize(subpart))
            if 1 <= token_count <= 6:
                phrases.append(subpart)
    deduped: list[str] = []
    for phrase in phrases:
        if phrase not in deduped:
            deduped.append(phrase)
    return deduped[:10]


def _score_node(node: dict[str, object], terms: list[str]) -> int:
    haystack = f"{node['title']} {node['path']}".lower()
    hay_tokens = set(_tokenize(haystack))
    score = 0
    for term in terms:
        lowered = term.lower()
        if lowered in haystack:
            score += 6 if len(lowered.split()) > 1 else 3
            continue
        if len(lowered.split()) == 1:
            for hay_token in hay_tokens:
                if len(hay_token) < 5:
                    continue
                if lowered in hay_token or hay_token in lowered:
                    score += 2
                    break
    title = str(node["title"]).lower()
    if any(keyword in title for keyword in ("selvevaluering", "opgaver")):
        score -= 2
    if str(node["node_type"]) == "section":
        score += 1
    return score


def _choose_target_nodes(book_url: str, description: str, limit: int = 16) -> list[dict[str, object]]:
    nodes = _all_nodes(book_url)
    terms = [*_extract_phrases(description), *_extract_keywords(description)]
    picked: dict[int, dict[str, object]] = {}
    for term in terms:
        scored = [
            (node, _score_node(node, [term]))
            for node in nodes
        ]
        for node, score in sorted(scored, key=lambda item: (-item[1], item[0]["path"]))[:3]:
            if score > 0:
                picked[int(node["page_id"])] = node
            if len(picked) >= limit:
                break
        if len(picked) >= limit:
            break
    if picked:
        return list(picked.values())[:limit]
    return nodes[: min(limit, len(nodes))]


def _expand_target_nodes(nodes: list[dict[str, object]], target_nodes: list[dict[str, object]], radius: int = 2) -> list[dict[str, object]]:
    by_page_id = {int(node["page_id"]): node for node in nodes}
    children_by_parent: dict[int | None, list[dict[str, object]]] = {}
    for node in nodes:
        children_by_parent.setdefault(node["parent_id"], []).append(node)

    selected: dict[int, dict[str, object]] = {}
    for node in target_nodes:
        page_id = int(node["page_id"])
        selected[page_id] = node
        parent_id = node["parent_id"]
        hop = 0
        while parent_id is not None and hop < radius:
            parent = by_page_id.get(int(parent_id))
            if parent is None:
                break
            selected[int(parent["page_id"])] = parent
            parent_id = parent["parent_id"]
            hop += 1
        for child in children_by_parent.get(page_id, [])[:6]:
            selected[int(child["page_id"])] = child
    return list(selected.values())


def _hydrate_nodes(book_url: str, nodes: list[dict[str, object]], max_pages: int = 32) -> dict[str, int]:
    hydrated = 0
    skipped = 0
    failed = 0
    for node in nodes[:max_pages]:
        page_id = int(node["page_id"])
        if store.get_page(book_url, page_id):
            skipped += 1
            continue
        try:
            _ensure_page(book_url, page_id)
            hydrated += 1
        except Exception:
            failed += 1
    return {"hydrated": hydrated, "skipped": skipped, "failed": failed}


def _targeted_prepare_book(book_ref: str, description: str) -> tuple[dict[str, object], list[dict[str, object]], dict[str, int]]:
    book = _ensure_book_structure(book_ref)
    nodes = _all_nodes(str(book["url"]))
    target_nodes = _choose_target_nodes(str(book["url"]), description)
    expanded = _expand_target_nodes(nodes, target_nodes)
    hydration = _hydrate_nodes(str(book["url"]), expanded)
    return book, expanded, hydration


def _default_output_path(book_title: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", book_title.lower()).strip("-")
    return Path.home() / "outputs" / f"{slug}-source-packet.html"


def _default_pdf_output_path(book_title: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", book_title.lower()).strip("-")
    return Path.home() / "outputs" / f"{slug}-source-packet.pdf"


def _find_chrome_binary() -> str:
    candidates = [
        os.environ.get("CHROME_BINARY"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise RuntimeError(
        "No Chrome-compatible browser found. Set CHROME_BINARY to a local Chrome/Chromium executable."
    )


def _render_pdf_from_html(html_path: Path, pdf_path: Path) -> None:
    chrome_binary = _find_chrome_binary()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        chrome_binary,
        "--headless=new",
        "--disable-gpu",
        "--run-all-compositor-stages-before-draw",
        f"--print-to-pdf={str(pdf_path)}",
        html_path.resolve().as_uri(),
    ]
    subprocess.run(command, check=True, capture_output=True, text=True)


def _html_page_block(page: dict[str, object], node: dict[str, object] | None) -> str:
    path = escape(str(page["path"]))
    title = escape(str(page["title"]))
    node_type = escape(str(page["node_type"]))
    source_link = ""
    if node and node.get("link"):
        source_link = f'<p class="meta"><a href="{escape(str(node["link"]))}">Open source page</a></p>'

    media_items = []
    for item in page["media"]:
        url = str(item.get("url", "")).strip()
        if not url:
            continue
        caption = escape(str(item.get("caption", "")).strip())
        description = escape(str(item.get("description", "")).strip())
        title_attr = escape(str(item.get("title", "")).strip())
        meta_text = " ".join(part for part in [caption, description] if part)
        media_items.append(
            f"""
            <figure class="media">
              <img src="{escape(url)}" alt="{title_attr or caption or title}" loading="lazy" />
              <figcaption>{meta_text or title_attr or "Image"}</figcaption>
            </figure>
            """
        )

    glossary = ""
    if page["glossary_terms"]:
        glossary = "<p class=\"meta\"><strong>Glossary terms:</strong> " + ", ".join(
            escape(str(term)) for term in page["glossary_terms"]
        ) + "</p>"

    headings = ""
    if page["headings"]:
        headings = "<p class=\"meta\"><strong>Headings:</strong> " + " | ".join(
            escape(str(heading)) for heading in page["headings"]
        ) + "</p>"

    text_html = "".join(f"<p>{escape(paragraph)}</p>" for paragraph in str(page["text"]).split("\n\n") if paragraph.strip())
    return f"""
    <section class="page-block" data-page-id="{page['page_id']}">
      <h2>{title}</h2>
      <p class="meta"><strong>Path:</strong> {path}</p>
      <p class="meta"><strong>Type:</strong> {node_type} | <strong>Page ID:</strong> {page['page_id']}</p>
      {source_link}
      {headings}
      {glossary}
      <div class="page-text">{text_html}</div>
      <div class="media-list">{''.join(media_items)}</div>
    </section>
    """


def _render_source_packet(book: dict[str, object], description: str | None, pages_with_nodes: list[tuple[dict[str, object], dict[str, object] | None]]) -> str:
    page_ids = [str(page["page_id"]) for page, _ in pages_with_nodes]
    summary = ""
    if description:
        summary = f"<section class=\"summary\"><h2>Request</h2><p>{escape(description)}</p></section>"
    toc_items = "".join(
        f'<li><a href="#page-{page["page_id"]}">{escape(str(page["path"]))}</a></li>'
        for page, _ in pages_with_nodes
    )
    content_blocks = []
    for page, node in pages_with_nodes:
        block = _html_page_block(page, node).replace(
            'class="page-block"',
            f'class="page-block" id="page-{page["page_id"]}"',
            1,
        )
        content_blocks.append(block)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{escape(str(book["title"]))} source packet</title>
  <style>
    body {{ font-family: Georgia, serif; margin: 0; background: #f5f1e8; color: #1f1a14; }}
    main {{ max-width: 960px; margin: 0 auto; padding: 32px 24px 96px; }}
    h1, h2 {{ font-family: "Iowan Old Style", Georgia, serif; }}
    .hero {{ background: linear-gradient(135deg, #e6f0dc, #f4e6c8); border: 1px solid #d7ccb6; padding: 24px; border-radius: 18px; }}
    .meta {{ font-size: 0.95rem; color: #54483d; }}
    .toc, .summary, .page-block {{ background: #fffdf9; border: 1px solid #ddd2bf; border-radius: 18px; padding: 20px; margin-top: 20px; }}
    .page-block {{ box-shadow: 0 8px 24px rgba(80, 61, 37, 0.06); }}
    .page-text p {{ line-height: 1.65; margin: 0 0 1rem; }}
    .media {{ margin: 20px 0; }}
    .media img {{ max-width: 100%; height: auto; display: block; border-radius: 10px; border: 1px solid #d7ccb6; }}
    .media figcaption {{ font-size: 0.95rem; color: #54483d; margin-top: 8px; }}
    a {{ color: #245c43; }}
  </style>
</head>
<body>
  <main>
    <section class="hero">
      <h1>{escape(str(book["title"]))} source packet</h1>
      <p class="meta"><strong>Book URL:</strong> <a href="{escape(str(book["url"]))}">{escape(str(book["url"]))}</a></p>
      <p class="meta"><strong>Included page IDs:</strong> {", ".join(page_ids)}</p>
    </section>
    {summary}
    <section class="toc">
      <h2>Included pages</h2>
      <ol>{toc_items}</ol>
    </section>
    {''.join(content_blocks)}
  </main>
</body>
</html>
"""


@mcp.tool(description="Refresh the logged-in iBog shelf into the local cache.")
def refresh_bookshelf() -> dict[str, Any]:
    result = refresh_shelf()
    result["hint"] = "Use list_books or choose a book title/url/isbn for further navigation."
    return result


@mcp.tool(description="List books available on the iBog shelf. Refreshes from iBog if needed.")
def list_books(query: str | None = None, limit: int = 20, refresh: bool = False) -> dict[str, Any]:
    if refresh or not store.list_books(limit=1):
        refresh_shelf()
    books = store.list_books(query=query, limit=limit)
    return {
        "count": len(books),
        "books": books,
    }


@mcp.tool(description="Get cached metadata for a single book by title, url, or isbn.")
def get_book(book_ref: str) -> dict[str, Any]:
    return _resolve_book(book_ref)


@mcp.tool(description="Fetch and cache the hierarchy for a book, preserving section and subpage structure.")
def get_book_structure(book_ref: str, query: str | None = None, node_type: str | None = None, limit: int = 80) -> dict[str, Any]:
    book = _ensure_book_structure(book_ref)
    nodes = store.list_nodes(str(book["url"]), query=query, node_type=node_type, limit=limit)
    return {
        "book": book,
        "count": len(nodes),
        "nodes": nodes,
    }


@mcp.tool(description="Search hierarchy node titles and paths inside a book, useful for paths like '3. Virus > 3.4 Coronavirus'.")
def find_hierarchy(book_ref: str, query: str, limit: int = 20) -> dict[str, Any]:
    book = _ensure_book_structure(book_ref)
    nodes = store.list_nodes(str(book["url"]), query=query, limit=limit)
    return {
        "book": book,
        "count": len(nodes),
        "matches": nodes,
    }


@mcp.tool(description="Fetch a single page by page id and return normalized text, headings, media, and links.")
def get_page(book_ref: str, page_id: int) -> dict[str, Any]:
    book = _ensure_book_structure(book_ref)
    page = _ensure_page(str(book["url"]), page_id)
    node = store.get_node(str(book["url"]), page_id)
    return {
        "book": book,
        "node": node,
        "page": page,
    }


@mcp.tool(description="Index a book's pages into the local cache so content search can run quickly later.")
def hydrate_book(book_ref: str, limit_pages: int | None = None) -> dict[str, Any]:
    book = _ensure_book_structure(book_ref)
    nodes = store.list_nodes(str(book["url"]), limit=10000)
    hydrated = 0
    skipped = 0
    failed: list[dict[str, object]] = []
    for node in nodes:
        if limit_pages is not None and hydrated >= limit_pages:
            break
        page_id = int(node["page_id"])
        if store.get_page(str(book["url"]), page_id):
            skipped += 1
            continue
        try:
            _ensure_page(str(book["url"]), page_id)
            hydrated += 1
        except Exception as exc:  # pragma: no cover - defensive live-network path
            failed.append(
                {
                    "page_id": page_id,
                    "title": node["title"],
                    "error": str(exc),
                }
            )
    return {
        "book": book,
        "hydrated_pages": hydrated,
        "skipped_cached_pages": skipped,
        "failed_pages": failed[:20],
        "failed_count": len(failed),
        "total_known_nodes": len(nodes),
    }


@mcp.tool(description="Search indexed page content across one book or across all cached books.")
def search_content(query: str, book_ref: str | None = None, limit: int = 10) -> dict[str, Any]:
    book_url = None
    if book_ref:
        book = _ensure_book_structure(book_ref)
        book_url = str(book["url"])
        if not store.search_pages(query=_sanitize_fts_query(query), book_url=book_url, limit=1):
            target_nodes = _choose_target_nodes(book_url, query)
            _hydrate_nodes(book_url, _expand_target_nodes(_all_nodes(book_url), target_nodes), max_pages=20)
    results = store.search_pages(query=_sanitize_fts_query(query), book_url=book_url, limit=limit)
    return {
        "count": len(results),
        "results": [
            {
                "book_url": row["book_url"],
                "page_id": row["page_id"],
                "title": row["title"],
                "path": row["path"],
                "node_type": row["node_type"],
                "snippet": row.get("snippet") or summarize_match_context(
                    page=type("PageLike", (), {"text": row["text"]})(),
                    query=query,
                ),
            }
            for row in results
        ],
    }


@mcp.tool(description="Retrieve glossary-oriented pages and terminology for a query inside a book.")
def lookup_terms(book_ref: str, query: str, limit: int = 10) -> dict[str, Any]:
    book = _ensure_book_structure(book_ref)
    glossary_nodes = store.list_nodes(str(book["url"]), node_type="glossary", limit=20)
    if glossary_nodes:
        for node in glossary_nodes:
            _ensure_page(str(book["url"]), int(node["page_id"]))
    results = store.search_pages(query=query, book_url=str(book["url"]), limit=limit)
    filtered = [
        {
            "page_id": row["page_id"],
            "title": row["title"],
            "path": row["path"],
            "glossary_terms": row["glossary_terms"],
            "snippet": row.get("snippet") or summarize_match_context(
                page=type("PageLike", (), {"text": row["text"]})(),
                query=query,
            ),
        }
        for row in results
        if row["glossary_terms"] or row["node_type"] == "glossary"
    ]
    return {
        "book": book,
        "count": len(filtered),
        "results": filtered,
    }


@mcp.tool(description="Find study-relevant pages from a free-form lesson or test description.")
def build_study_guide(description: str, book_ref: str | None = None, limit: int = 12) -> dict[str, Any]:
    keywords = _extract_keywords(description)
    phrases = _extract_phrases(description)
    if not keywords:
        raise ValueError("No useful keywords found in the study description.")
    prepared_book = None
    target_nodes: list[dict[str, object]] = []
    hydration = {"hydrated": 0, "skipped": 0, "failed": 0}
    if book_ref:
        prepared_book, target_nodes, hydration = _targeted_prepare_book(book_ref, description)
    searches: list[dict[str, Any]] = []
    page_hits: dict[tuple[str, int], dict[str, Any]] = {}
    hierarchy_hits: dict[tuple[str, int], dict[str, Any]] = {}

    if prepared_book is not None:
        for node in target_nodes[:limit]:
            hierarchy_hits[(str(prepared_book["url"]), int(node["page_id"]))] = {
                "book_url": str(prepared_book["url"]),
                "page_id": int(node["page_id"]),
                "title": str(node["title"]),
                "path": str(node["path"]),
                "node_type": str(node["node_type"]),
                "matched_keywords": [],
                "match_source": "hierarchy",
            }

    for term in [*phrases, *keywords]:
        result = search_content(query=term, book_ref=book_ref, limit=max(4, limit))
        searches.append({"term": term, "matches": result["count"]})
        for hit in result["results"]:
            key = (str(hit["book_url"]), int(hit["page_id"]))
            existing = page_hits.get(key)
            if existing is None:
                hit_copy = dict(hit)
                hit_copy["matched_keywords"] = [term]
                hit_copy["match_source"] = "content"
                page_hits[key] = hit_copy
            else:
                existing["matched_keywords"].append(term)

    for key, hit in hierarchy_hits.items():
        page_hits.setdefault(key, hit)

    ranked = sorted(
        page_hits.values(),
        key=lambda item: (
            -len(item["matched_keywords"]),
            0 if item["match_source"] == "content" else 1,
            item["path"],
        ),
    )[:limit]
    for item in ranked:
        item["matched_keywords"] = sorted(set(item["matched_keywords"]))
    return {
        "book": prepared_book,
        "keywords": keywords,
        "phrases": phrases,
        "hydration": hydration,
        "searches": searches,
        "candidate_paths": [node["path"] for node in target_nodes[: min(10, len(target_nodes))]],
        "results": ranked,
    }


@mcp.tool(description="Build one large HTML source packet from selected page ids after retrieval has identified relevant pages.")
def build_source_packet_from_pages(
    book_ref: str,
    page_ids: list[int],
    description: str | None = None,
    output_path: str | None = None,
) -> dict[str, Any]:
    if not page_ids:
        raise ValueError("Provide at least one page id.")
    book = _ensure_book_structure(book_ref)
    pages_with_nodes: list[tuple[dict[str, object], dict[str, object] | None]] = []
    seen: set[int] = set()
    for page_id in page_ids:
        if page_id in seen:
            continue
        seen.add(page_id)
        page = _ensure_page(str(book["url"]), int(page_id))
        node = store.get_node(str(book["url"]), int(page_id))
        pages_with_nodes.append((page, node))

    destination = Path(output_path).expanduser() if output_path else _default_output_path(str(book["title"]))
    destination.parent.mkdir(parents=True, exist_ok=True)
    html = _render_source_packet(book, description, pages_with_nodes)
    destination.write_text(html, encoding="utf-8")
    return {
        "book": book,
        "output_path": str(destination),
        "page_count": len(pages_with_nodes),
        "page_ids": [page["page_id"] for page, _ in pages_with_nodes],
    }


@mcp.tool(description="Build a PDF source packet directly from selected page ids after retrieval has identified relevant pages.")
def build_source_packet_pdf_from_pages(
    book_ref: str,
    page_ids: list[int],
    description: str | None = None,
    output_path: str | None = None,
) -> dict[str, Any]:
    book = _ensure_book_structure(book_ref)
    html_output = _default_output_path(str(book["title"]))
    packet = build_source_packet_from_pages(
        book_ref=book_ref,
        page_ids=page_ids,
        description=description,
        output_path=str(html_output),
    )
    pdf_destination = Path(output_path).expanduser() if output_path else _default_pdf_output_path(str(book["title"]))
    _render_pdf_from_html(Path(str(packet["output_path"])), pdf_destination)
    return {
        "book": book,
        "html_output_path": str(packet["output_path"]),
        "pdf_output_path": str(pdf_destination),
        "page_count": packet["page_count"],
        "page_ids": packet["page_ids"],
    }

def main() -> None:
    mcp.run()
