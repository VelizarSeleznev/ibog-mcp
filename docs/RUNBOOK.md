# Runbook

This project uses Python and `uv`.

## Local setup
- Create the virtual environment and install dependencies:
```bash
uv sync
```
- Run the MCP server over stdio:
```bash
uv run ibog-mcp
```
- Optional environment variables:
  - `IBOG_CACHE_DB`: path to the SQLite cache database.
  - `IBOG_SESSION_FILE`: path to a cookie/session JSON file.
  - `PINCHTAB_URL`: Pinchtab base URL for session refresh or fallback browsing.
  - `CHROME_BINARY`: optional path to Chrome/Chromium for direct PDF export.

## Common commands

### Verify (recommended)
```bash
./scripts/verify.sh
```

### CI checks (same as CI)
```bash
./scripts/ci.sh
```

### Run tests
```bash
uv run pytest
```

### Run the server directly
```bash
uv run python -m ibog_mcp
```

### Typical study flow
1. Use `build_study_guide` to retrieve relevant candidate pages from a test description.
2. Review the returned `page_id` values.
3. Use `build_source_packet_from_pages` to assemble one large HTML packet from the chosen pages.
4. Use `build_source_packet_pdf_from_pages` to export the same selection directly to PDF.

## Troubleshooting
- `uv sync` fails:
  Ensure `uv` is installed at `/Users/velizard/.local/bin/uv` and that Python 3.14
  is available.
- Book page requests return empty Nuxt shells:
  Use the `/?type=834` endpoints through the client instead of scraping HTML shells.
- A page requires browser interaction:
  Configure `PINCHTAB_URL` and use the session refresh/fallback path.
