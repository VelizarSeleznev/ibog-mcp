# Architecture

`ibog-mcp` is an API-first MCP server. It talks directly to iBog shelf APIs and
Systime book APIs where possible, caches normalized book/page data locally, and
uses Pinchtab only for login/session refresh or as a fallback for pages that are
not sufficiently exposed through HTTP endpoints.

## Invariants (must stay true)
- Direct HTTP/API retrieval is the default path; browser automation is fallback-only.
- Tool outputs must preserve source identity: every retrieved page, chunk, glossary
  entry, or material item must carry book and page identifiers.
- Normalized hierarchy must preserve parent/child relationships from the source
  book so callers can navigate by section, subpage, or activity.
- The cache must be incremental. The server may reference all books, but it must
  not require bulk indexing of the entire shelf up front.

## Boundaries
- `src/ibog_mcp/client.py` handles remote HTTP and session-aware fetching.
- `src/ibog_mcp/normalize.py` converts raw shelf/book payloads into typed local models.
- `src/ibog_mcp/store.py` owns SQLite schema, caching, and FTS search.
- `src/ibog_mcp/server.py` exposes MCP tools and must not embed parsing or SQL.
- Pinchtab integration lives behind a dedicated session/fallback boundary and must
  not leak browser-specific details into the core data model.
