# Project Map

Start with `src/ibog_mcp/server.py` for the MCP tool surface, then read
`src/ibog_mcp/client.py` and `src/ibog_mcp/normalize.py` for how iBog/Systime
data is fetched and shaped.

## Entry points
- Verification: `./scripts/verify.sh`
- CI: `./scripts/ci.sh`

## Paths and responsibilities
| Path | Purpose | Owner |
| --- | --- | --- |
| `src/ibog_mcp/server.py` | MCP server entrypoint and tool registration | agent |
| `src/ibog_mcp/client.py` | Shelf/book API client and session-aware fetches | agent |
| `src/ibog_mcp/normalize.py` | Raw payload normalization into typed entities | agent |
| `src/ibog_mcp/store.py` | SQLite cache and FTS-backed search | agent |
| `src/ibog_mcp/models.py` | Shared dataclasses and typed records | agent |
| `tests/` | Focused tests for normalization and storage behavior | agent |
| `docs/` | System-of-record docs and execution plans | agent |
