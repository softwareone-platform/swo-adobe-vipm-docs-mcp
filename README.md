# Adobe VIP Marketplace Docs MCP Server

[![CI](https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)](https://www.python.org/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)

A local [MCP](https://modelcontextprotocol.io/) server that lets Claude, or any other MCP client, look things up in the [Adobe VIP Marketplace Partner API documentation](https://developer.adobe.com/vipmp/docs/).

It works from [Adobe's own source for those docs](https://github.com/AdobeDocs/VIPMP), ships with a copy so it works offline, and picks up Adobe's changes by itself within a couple of hours.

Ask things like:

- "What are the error codes for LGA enrollment?"
- "Show me the request body for `POST /v3/customers`."
- "Check this order JSON before I send it."
- "What changed in the API since November?"

## Install

### With uv

This is the simplest way. [uv](https://docs.astral.sh/uv/) installs Python if you don't have it, and `@latest` keeps the server up to date.

```json
{
  "mcpServers": {
    "vipmp-docs": {
      "command": "uvx",
      "args": ["vipmp-docs-mcp@latest"]
    }
  }
}
```

For Claude Desktop, that goes in `%APPDATA%\Claude\claude_desktop_config.json` on Windows or `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS. For Claude Code, run:

```bash
claude mcp add vipmp-docs -- uvx vipmp-docs-mcp@latest
```

`@latest` checks PyPI at startup. If you need to start offline, use `vipmp-docs-mcp` without it. uv then keeps the version it has until you run `uv cache clean vipmp-docs-mcp`.

### Without uv

With Python 3.12 or later and [pipx](https://pipx.pypa.io/):

```bash
pipx install vipmp-docs-mcp
```

```json
{
  "mcpServers": {
    "vipmp-docs": {
      "command": "vipmp-docs-mcp"
    }
  }
}
```

Run `pipx upgrade vipmp-docs-mcp` now and then for new features. The documentation itself updates without it. If the client can't find the command, use the full path that `pipx list` shows.

## Tools

| Tool | What it does |
|---|---|
| `search_vipmp_docs(query, max_results?, area?)` | Finds the best pages, with their most relevant sections |
| `get_vipmp_page(path, section?)` | Reads a page, or one section of it |
| `list_vipmp_docs(area?)` | Lists every page |
| `get_vipmp_code_examples(docs_path, language?)` | Returns the code samples on a page |
| `list_vipmp_endpoints()` | Lists every endpoint |
| `describe_vipmp_endpoint(method, path)` | Fields, sample request, errors and release notes for one endpoint |
| `get_vipmp_schema(resource_name?)` | Fields of a resource, such as Customer or Address |
| `list_vipmp_error_codes(query?)` | Error and reason codes, by code, endpoint or text |
| `list_vipmp_status_codes(query?)` | Account, order and subscription statuses, such as 1000 |
| `list_vipmp_releases(since?, section?, query?, limit?)` | Release notes: `production`, `sandbox` or `upcoming` |
| `validate_vipmp_request(endpoint, body_json)` | Checks a request body, including nested objects |
| `generate_vipmp_request(endpoint, body_json?, language?)` | Writes the call in curl, PowerShell, Python or C# |
| `get_vipmp_tips(topic)` | SoftwareOne's own tips, which Adobe's docs don't cover |
| `list_vipmp_tip_topics()` | Lists the topics that have tips |
| `vipmp_server_info()` | Server version, and how current the docs are |

`area` is `api`, `sandbox`, `bridge` or `ai-kit`.

**About validation:** Adobe publishes no formal schema, so bodies are checked against its sample requests and field tables. That catches misspelt fields, wrong types, lengths and formats, but a clean result doesn't guarantee Adobe will accept the request.

## Prompts

| Prompt | Arguments |
|---|---|
| `review_request_body` | `endpoint`, `body_json` |
| `debug_error_code` | `code`, `endpoint?` |
| `draft_order` | `customer_id`, `offers`, `market_segment?` |
| `summarize_recent_changes` | `since?`, `area?` |
| `check_feature_status` | `feature` |
| `check_3yc_eligibility` | `customer_id`, `desired_commit_quantity?` |
| `start_vipmp_learning` | `role?`, `goal?`; suggests which walkthrough to start with |
| `learn_customer_lifecycle`, `learn_ordering_flow`, `learn_3yc`, `learn_subscriptions_and_renewals`, `learn_returns_and_refunds`, `learn_auth_and_sandbox` | none; walkthroughs for people new to VIP Marketplace |

## How it stays current

1. Every hour, a [GitHub workflow](.github/workflows/publish-content.yml) checks Adobe's repository. If the docs changed, it turns them into one content file and publishes that to this repository's [`content` branch](https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/tree/content).
2. The server checks that branch at startup and then hourly, in the background. It verifies a download before using it, and keeps what it has if anything goes wrong.

Set `VIPMP_DISABLE_CONTENT_UPDATES=1` to stay on the copy you have. GitHub is the only site the server contacts.

The downloaded content and the log file (`server.log`) are in:

- Windows: `%LOCALAPPDATA%\swo-adobe-vipm-docs-mcp`
- macOS: `~/Library/Caches/swo-adobe-vipm-docs-mcp`
- Linux: `~/.cache/swo-adobe-vipm-docs-mcp`

## Upgrading from 0.18 or earlier

- These tools are gone, because there is no longer a page cache, sitemap or local index to manage: `warm cache`, `cache stats`, `cache clear`, `refresh sitemap` and `rebuild index`.
- `list_vipmp_releases` calls the main stream `production` instead of `api_changes`, and `earlier` is gone.
- The Claude Desktop extension (`.mcpb`) is no longer published. Use one of the installs above.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). SoftwareOne's tips are in [`tips.md`](src/vipmp_docs_mcp/content/tips.md); every `##` heading with content becomes a topic.

## License

[Apache License 2.0](LICENSE). Copyright © 2026 SoftwareOne AG. See [NOTICE](NOTICE) for attribution.

_Adobe, Adobe VIP Marketplace, and related marks are trademarks of Adobe Inc. This project is not affiliated with, endorsed by, or sponsored by Adobe Inc._
