from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ibog_mcp.models import BookRecord, NodeRecord, PageRecord


class CacheStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS books (
              url TEXT PRIMARY KEY,
              shelf_uid INTEGER,
              title TEXT NOT NULL,
              isbn TEXT,
              subjects TEXT,
              publisher TEXT,
              media_type TEXT,
              access_granted_by_json TEXT NOT NULL DEFAULT '[]',
              last_refreshed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS nodes (
              book_url TEXT NOT NULL,
              page_id INTEGER NOT NULL,
              title TEXT NOT NULL,
              parent_id INTEGER,
              depth INTEGER NOT NULL,
              node_type TEXT NOT NULL,
              path TEXT NOT NULL,
              link TEXT NOT NULL,
              author TEXT,
              has_children INTEGER NOT NULL DEFAULT 0,
              stats_characters INTEGER,
              stats_words INTEGER,
              stats_quizzes INTEGER,
              stats_videos INTEGER,
              stats_images INTEGER,
              last_refreshed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              PRIMARY KEY (book_url, page_id)
            );

            CREATE TABLE IF NOT EXISTS pages (
              book_url TEXT NOT NULL,
              page_id INTEGER NOT NULL,
              title TEXT NOT NULL,
              node_type TEXT NOT NULL,
              path TEXT NOT NULL,
              breadcrumbs_json TEXT NOT NULL,
              text TEXT NOT NULL,
              headings_json TEXT NOT NULL,
              glossary_terms_json TEXT NOT NULL,
              media_json TEXT NOT NULL,
              external_links_json TEXT NOT NULL,
              source_status INTEGER,
              last_refreshed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              PRIMARY KEY (book_url, page_id)
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
              book_url UNINDEXED,
              page_id UNINDEXED,
              title,
              path,
              text,
              tokenize = 'unicode61'
            );
            """
        )
        self.conn.commit()

    def upsert_books(self, books: list[BookRecord]) -> None:
        self.conn.executemany(
            """
            INSERT INTO books (
              url, shelf_uid, title, isbn, subjects, publisher, media_type, access_granted_by_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
              shelf_uid=excluded.shelf_uid,
              title=excluded.title,
              isbn=excluded.isbn,
              subjects=excluded.subjects,
              publisher=excluded.publisher,
              media_type=excluded.media_type,
              access_granted_by_json=excluded.access_granted_by_json,
              last_refreshed=CURRENT_TIMESTAMP
            """,
            [
                (
                    book.url,
                    book.shelf_uid,
                    book.title,
                    book.isbn,
                    book.subjects,
                    book.publisher,
                    book.media_type,
                    json.dumps(book.access_granted_by, ensure_ascii=False),
                )
                for book in books
            ],
        )
        self.conn.commit()

    def list_books(self, query: str | None = None, limit: int = 20) -> list[dict[str, object]]:
        sql = """
            SELECT url, shelf_uid, title, isbn, subjects, publisher, media_type, access_granted_by_json
            FROM books
        """
        params: list[object] = []
        if query:
            sql += " WHERE title LIKE ? OR subjects LIKE ? OR publisher LIKE ?"
            like = f"%{query}%"
            params.extend([like, like, like])
        sql += " ORDER BY title LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
        return [
            {
                "url": row["url"],
                "shelf_uid": row["shelf_uid"],
                "title": row["title"],
                "isbn": row["isbn"],
                "subjects": row["subjects"],
                "publisher": row["publisher"],
                "media_type": row["media_type"],
                "access_granted_by": json.loads(row["access_granted_by_json"]),
            }
            for row in rows
        ]

    def get_book_by_ref(self, ref: str) -> dict[str, object] | None:
        row = self.conn.execute(
            """
            SELECT url, shelf_uid, title, isbn, subjects, publisher, media_type, access_granted_by_json
            FROM books
            WHERE url = ? OR title = ? OR isbn = ?
            ORDER BY title
            LIMIT 1
            """,
            (ref, ref, ref),
        ).fetchone()
        if not row:
            row = self.conn.execute(
                """
                SELECT url, shelf_uid, title, isbn, subjects, publisher, media_type, access_granted_by_json
                FROM books
                WHERE title LIKE ?
                ORDER BY title
                LIMIT 1
                """,
                (f"%{ref}%",),
            ).fetchone()
        if not row:
            return None
        return {
            "url": row["url"],
            "shelf_uid": row["shelf_uid"],
            "title": row["title"],
            "isbn": row["isbn"],
            "subjects": row["subjects"],
            "publisher": row["publisher"],
            "media_type": row["media_type"],
            "access_granted_by": json.loads(row["access_granted_by_json"]),
        }

    def replace_nodes(self, book_url: str, nodes: list[NodeRecord]) -> None:
        self.conn.execute("DELETE FROM nodes WHERE book_url = ?", (book_url,))
        self.conn.executemany(
            """
            INSERT INTO nodes (
              book_url, page_id, title, parent_id, depth, node_type, path, link,
              author, has_children, stats_characters, stats_words, stats_quizzes,
              stats_videos, stats_images
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    node.book_url,
                    node.page_id,
                    node.title,
                    node.parent_id,
                    node.depth,
                    node.node_type,
                    node.path,
                    node.link,
                    node.author,
                    int(node.has_children),
                    node.stats_characters,
                    node.stats_words,
                    node.stats_quizzes,
                    node.stats_videos,
                    node.stats_images,
                )
                for node in nodes
            ],
        )
        self.conn.commit()

    def list_nodes(
        self,
        book_url: str,
        query: str | None = None,
        node_type: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, object]]:
        sql = """
            SELECT book_url, page_id, title, parent_id, depth, node_type, path, link,
                   author, has_children, stats_characters, stats_words, stats_quizzes,
                   stats_videos, stats_images
            FROM nodes
            WHERE book_url = ?
        """
        params: list[object] = [book_url]
        if query:
            sql += " AND (title LIKE ? OR path LIKE ?)"
            like = f"%{query}%"
            params.extend([like, like])
        if node_type:
            sql += " AND node_type = ?"
            params.append(node_type)
        sql += " ORDER BY depth, page_id LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_node(self, book_url: str, page_id: int) -> dict[str, object] | None:
        row = self.conn.execute(
            """
            SELECT book_url, page_id, title, parent_id, depth, node_type, path, link,
                   author, has_children, stats_characters, stats_words, stats_quizzes,
                   stats_videos, stats_images
            FROM nodes
            WHERE book_url = ? AND page_id = ?
            """,
            (book_url, page_id),
        ).fetchone()
        return dict(row) if row else None

    def upsert_page(self, page: PageRecord) -> None:
        self.conn.execute(
            """
            INSERT INTO pages (
              book_url, page_id, title, node_type, path, breadcrumbs_json, text,
              headings_json, glossary_terms_json, media_json, external_links_json, source_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(book_url, page_id) DO UPDATE SET
              title=excluded.title,
              node_type=excluded.node_type,
              path=excluded.path,
              breadcrumbs_json=excluded.breadcrumbs_json,
              text=excluded.text,
              headings_json=excluded.headings_json,
              glossary_terms_json=excluded.glossary_terms_json,
              media_json=excluded.media_json,
              external_links_json=excluded.external_links_json,
              source_status=excluded.source_status,
              last_refreshed=CURRENT_TIMESTAMP
            """,
            (
                page.book_url,
                page.page_id,
                page.title,
                page.node_type,
                page.path,
                json.dumps(page.breadcrumbs, ensure_ascii=False),
                page.text,
                json.dumps(page.headings, ensure_ascii=False),
                json.dumps(page.glossary_terms, ensure_ascii=False),
                json.dumps(page.media, ensure_ascii=False),
                json.dumps(page.external_links, ensure_ascii=False),
                page.source_status,
            ),
        )
        self.conn.execute(
            "DELETE FROM pages_fts WHERE book_url = ? AND page_id = ?",
            (page.book_url, page.page_id),
        )
        self.conn.execute(
            """
            INSERT INTO pages_fts (book_url, page_id, title, path, text)
            VALUES (?, ?, ?, ?, ?)
            """,
            (page.book_url, page.page_id, page.title, page.path, page.text),
        )
        self.conn.commit()

    def get_page(self, book_url: str, page_id: int) -> dict[str, object] | None:
        row = self.conn.execute(
            """
            SELECT * FROM pages WHERE book_url = ? AND page_id = ?
            """,
            (book_url, page_id),
        ).fetchone()
        return self._row_to_page(row) if row else None

    def search_pages(
        self,
        query: str,
        book_url: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, object]]:
        sql = """
            SELECT p.*, snippet(pages_fts, 4, '[', ']', ' … ', 18) AS snippet
            FROM pages_fts
            JOIN pages p
              ON p.book_url = pages_fts.book_url AND p.page_id = pages_fts.page_id
            WHERE pages_fts MATCH ?
        """
        params: list[object] = [query]
        if book_url:
            sql += " AND p.book_url = ?"
            params.append(book_url)
        sql += " ORDER BY rank LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
        results: list[dict[str, object]] = []
        for row in rows:
            page = self._row_to_page(row)
            page["snippet"] = row["snippet"]
            results.append(page)
        return results

    def _row_to_page(self, row: sqlite3.Row) -> dict[str, object]:
        return {
            "book_url": row["book_url"],
            "page_id": row["page_id"],
            "title": row["title"],
            "node_type": row["node_type"],
            "path": row["path"],
            "breadcrumbs": json.loads(row["breadcrumbs_json"]),
            "text": row["text"],
            "headings": json.loads(row["headings_json"]),
            "glossary_terms": json.loads(row["glossary_terms_json"]),
            "media": json.loads(row["media_json"]),
            "external_links": json.loads(row["external_links_json"]),
            "source_status": row["source_status"],
            "last_refreshed": row["last_refreshed"],
        }
