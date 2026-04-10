from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

import httpx

from ibog_mcp.config import Settings


class IbogClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.http = httpx.Client(
            timeout=30.0,
            headers={"User-Agent": settings.user_agent},
            follow_redirects=True,
        )

    def close(self) -> None:
        self.http.close()

    def fetch_shelf_books(self) -> list[dict[str, Any]]:
        if self.settings.pinchtab_url:
            return self._fetch_shelf_books_via_pinchtab()
        raise RuntimeError(
            "Shelf access requires PINCHTAB_URL for now. "
            "Set PINCHTAB_URL to a logged-in Pinchtab instance."
        )

    def fetch_book_root(self, book_url: str) -> dict[str, Any]:
        return self.http.get(self._book_api_url(book_url)).json()

    def fetch_page_payload(self, book_url: str, page_id: int) -> dict[str, Any]:
        return self.http.get(self._book_api_url(book_url, page_id)).json()

    def _book_api_url(self, book_url: str, page_id: int | None = None) -> str:
        parsed = urlparse(book_url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if page_id is None:
            return f"{base}/api/?type=834"
        return f"{base}/api/?type=834&id={page_id}"

    def _fetch_shelf_books_via_pinchtab(self) -> list[dict[str, Any]]:
        base = self.settings.pinchtab_url.rstrip("/")
        navigate_resp = self.http.post(f"{base}/navigate", json={"url": "https://ibog.dk/"}).raise_for_status()
        _ = navigate_resp
        expression = (
            "(() => {"
            "const xhr=new XMLHttpRequest();"
            "xhr.open('GET','/api/?eID=publications_list',false);"
            "xhr.withCredentials=true;"
            "xhr.send(null);"
            "return JSON.parse(xhr.responseText).publications;"
            "})()"
        )
        resp = self.http.post(f"{base}/evaluate", json={"expression": expression})
        resp.raise_for_status()
        payload = resp.json()
        books = payload.get("result")
        if not isinstance(books, list):
            raise RuntimeError(f"Unexpected Pinchtab shelf payload: {json.dumps(payload)[:400]}")
        return books
