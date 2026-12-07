# Google Search Console MCP Server (`gsc-mcp`)

A lightweight, local [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server in Python for connecting AI assistants (Antigravity, Claude Desktop, Cursor, etc.) to **Google Search Console** over stdio.

## Features

- **Search Analytics (`query_search_analytics`)** — Query clicks, impressions, CTR, and average position grouped by `query`, `page`, `country`, `device`, `date`, or `searchAppearance`, with filter groups and pagination.
- **URL Inspection (`inspect_url`)** — Check Google's live index status, coverage, canonical URL, and crawl details for any URL.
- **Properties (`list_sites`, `get_site`)** — List verified Search Console properties and inspect permission levels.
- **Sitemaps (`list_sitemaps`, `get_sitemap`, `submit_sitemap`, `delete_sitemap`)** — Inspect, submit, and delete sitemaps.
- **Flexible Auth** — Supports both **OAuth 2.0** (personal Google account) and **Service Account** JSON keys, defaulting to read-only scope (`webmasters.readonly`).

---

## Requirements

- Python 3.10+
- [`uv`](https://docs.astral.sh/uv/) (recommended) or `pip`
- A Google Cloud project with the **Google Search Console API** enabled

---

## Installation

Clone the repository and install dependencies:

```bash
git clone https://github.com/Danidu-Kulathunga/GSC-MCP-Antigravity.git
cd GSC-MCP-Antigravity
uv sync
```

---

## Google Cloud & Credential Setup

### Step 1: Enable the API
1. Open [Google Cloud Console](https://console.cloud.google.com/) and select or create a project.
2. Go to **APIs & Services → Library**.
3. Search for **Google Search Console API** and click **Enable**.

### Step 2: Choose an Authentication Method

#### Option A: OAuth 2.0 (Best for personal Google accounts)
1. In Google Cloud Console, go to **Google Auth platform → Audience** (or **APIs & Services → OAuth consent screen**):
   - Set **User Type** to **External** (or **Internal** for Google Workspace-only use).
   - Under **Test users**, add the Google email address that has access to your Search Console properties.
2. Go to **APIs & Services → Credentials → + Create Credentials → OAuth client ID**:
   - Choose **Desktop app**, click **Create**, and download the JSON file as `client_secret.json`.
3. Run the one-time browser login helper:
   ```bash
   uv run gsc-mcp-auth --client-secrets "client_secret.json" --token-file ".gsc_token.json"
   ```
   Sign in and approve access in the browser window that opens. This saves `.gsc_token.json` locally.

#### Option B: Service Account (Best for headless/automation)
1. In Google Cloud Console, go to **APIs & Services → Credentials → + Create Credentials → Service account**, enter a name, and click **Done**.
2. Open the service account → **Keys** tab → **Add Key → Create new key → JSON → Create**, and save the file as `service-account.json`.
3. Copy the service account email (`...@...iam.gserviceaccount.com`).
4. Open [Google Search Console](https://search.google.com/search-console) → select your property → **Settings → Users and permissions → Add user** → paste the email and grant **Restricted** or **Full** access.

> **Read-only by default:** When `GSC_READONLY` is unset or `true`, the server both requests the `https://www.googleapis.com/auth/webmasters.readonly` scope **and** omits `submit_sitemap` and `delete_sitemap` from the exposed MCP tool list, so the AI assistant has no route to make changes accidentally. Set `GSC_READONLY=false` only when you explicitly want sitemap write tools enabled.

---

## MCP Client Configuration

Add the server to your MCP client config (e.g., `~/.gemini/config/mcp_config.json` for Antigravity, or `claude_desktop_config.json` for Claude Desktop):

### Using OAuth 2.0
```json
{
  "mcpServers": {
    "google-search-console": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/path/to/gsc-mcp",
        "gsc-mcp"
      ],
      "env": {
        "GSC_OAUTH_TOKEN_FILE": "/path/to/gsc-mcp/.gsc_token.json",
        "GSC_READONLY": "true"
      }
    }
  }
}
```

### Using a Service Account
```json
{
  "mcpServers": {
    "google-search-console": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/path/to/gsc-mcp",
        "gsc-mcp"
      ],
      "env": {
        "GSC_SERVICE_ACCOUNT_FILE": "/path/to/service-account.json",
        "GSC_READONLY": "true"
      }
    }
  }
}
```

---

## Available Tools

| Tool | Description |
| :--- | :--- |
| `list_sites` | List all verified Search Console properties and permission levels |
| `get_site` | Get metadata and permission level for a specific property |
| `query_search_analytics` | Query clicks, impressions, CTR, and position with dimensions, filters, and pagination |
| `inspect_url` | Inspect Google index status, coverage, and canonical URL for a specific URL |
| `list_sitemaps` | List submitted sitemaps and their status/errors/warnings |
| `get_sitemap` | Get details for a specific submitted sitemap |
| `submit_sitemap` | Submit a sitemap (`GSC_READONLY=false` required) |
| `delete_sitemap` | Delete a sitemap (`GSC_READONLY=false` required) |

---

## Development & Tests

```bash
uv sync --extra dev
uv run pytest -v
```

## License

[MIT](LICENSE)
