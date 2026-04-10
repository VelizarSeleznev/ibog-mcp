# ibog-mcp

`ibog-mcp` is a Model Context Protocol server for browsing, indexing, and
retrieving content from iBog/Systime books through their structured APIs.

The server is designed for study and retrieval workflows where a smaller model
collects relevant book context and a larger model answers with the right amount
of detail.

## Requirements

- Python 3.14+
- [`uv`](https://docs.astral.sh/uv/)
- Access to an authenticated iBog session

The server uses direct HTTP/API access where possible. For shelf access and
session refresh, it currently relies on either:

- `PINCHTAB_URL` pointing at a logged-in Pinchtab instance, or
- `IBOG_SESSION_FILE` pointing at a session/cookie JSON file

## Install

```bash
git clone <YOUR_REPO_URL> ibog-mcp
cd ibog-mcp
uv sync
```

## Run

Run the MCP server over stdio:

```bash
uv run ibog-mcp
```

Or run the module directly:

```bash
uv run python -m ibog_mcp
```

## Configure

Optional environment variables:

- `IBOG_CACHE_DB`: path to the SQLite cache database
- `IBOG_SESSION_FILE`: path to a cookie/session JSON file
- `PINCHTAB_URL`: Pinchtab base URL for session refresh or fallback browsing
- `CHROME_BINARY`: optional path to Chrome/Chromium for direct PDF export
- `IBOG_USER_AGENT`: override the default user agent string

Example:

```bash
export PINCHTAB_URL="http://127.0.0.1:9867"
uv run ibog-mcp
```

## MCP Config Example

For a Codex-style MCP client:

```toml
[mcp_servers.ibog_mcp]
command = "/path/to/uv"
args = ["run", "ibog-mcp"]
cwd = "/path/to/ibog-mcp"

[mcp_servers.ibog_mcp.env]
PINCHTAB_URL = "http://127.0.0.1:9867"
```

If you use a session file instead of Pinchtab:

```toml
[mcp_servers.ibog_mcp]
command = "/path/to/uv"
args = ["run", "ibog-mcp"]
cwd = "/path/to/ibog-mcp"

[mcp_servers.ibog_mcp.env]
IBOG_SESSION_FILE = "/path/to/session.json"
```

## Verify

```bash
./scripts/verify.sh
```

## Docs

- Runbook: `docs/RUNBOOK.md`
- Architecture: `docs/ARCHITECTURE.md`
- Project map: `docs/PROJECT_MAP.md`
