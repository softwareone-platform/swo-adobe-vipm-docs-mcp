# Adobe VIP Marketplace docs, inside Claude

[![CI](https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)](https://www.python.org/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)

If you build against Adobe's VIP Marketplace Partner API, you know the routine: a dozen docs tabs open, hunting for one error code. This saves you the hunt. Connect it to Claude, then just ask.

> "I'm getting error 1117 when I create a customer. What's wrong?"
>
> "Show me what a renewal order looks like."
>
> "Can you check this JSON before I send it?"
>
> "What has Adobe changed since November?"

It's a small [MCP](https://modelcontextprotocol.io/) server that runs on your own machine, and it works with Claude Desktop, Claude Code and other MCP clients. The answers come from [Adobe's own source](https://github.com/AdobeDocs/VIPMP) for the [VIP Marketplace docs](https://developer.adobe.com/vipmp/docs/), and new docs from Adobe arrive by themselves, usually within a couple of hours.

## Get started

There are two ways to install it. If you're not sure, go with the first.

### Option 1: with uv

[Install uv](https://docs.astral.sh/uv/getting-started/installation/) if you don't have it. It takes care of everything else, including Python.

**Claude Code:** run this, and you're done.

```bash
claude mcp add vipmp-docs -- uvx vipmp-docs-mcp@latest
```

**Claude Desktop:** add this to your config file, then restart Claude.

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

You'll find the config file here:

- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`

The `@latest` part keeps you up to date, but it checks for a new version each time it starts, so it needs a connection. Often offline? Leave `@latest` off, and run `uv cache clean vipmp-docs-mcp` whenever you want to upgrade.

### Option 2: without uv

You'll need Python 3.12 or later, and [pipx](https://pipx.pypa.io/).

```bash
pipx install vipmp-docs-mcp
```

**Claude Code:**

```bash
claude mcp add vipmp-docs -- vipmp-docs-mcp
```

**Claude Desktop:** add this to the same config file as above, then restart Claude.

```json
{
  "mcpServers": {
    "vipmp-docs": {
      "command": "vipmp-docs-mcp"
    }
  }
}
```

Run `pipx upgrade vipmp-docs-mcp` now and then to pick up new features. You don't need to do that for new docs; those still arrive by themselves.

### Try it out

Ask Claude something like *"What do I need to send to create a VIP Marketplace customer?"* If it answers with fields and a sample request, you're all set.

If it isn't working:

- **Claude can't find the command?** Use its full path in the config instead. `where uvx` (Windows) or `which uvx` (macOS and Linux) shows it; for Option 2, look up `vipmp-docs-mcp` the same way.
- **Not sure how current the docs are?** Ask Claude for the "VIPMP server info".
- **Still stuck?** [Open an issue](https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/issues) and we'll take a look. The log file helps; [here's where it is](#where-things-are-kept).

## What it can do

You don't need to remember any of these names. Claude picks the right tool from your question.

**Find things**

| Tool | What it's for |
|---|---|
| `search_vipmp_docs` | Search all the docs, or just the API, sandbox, Bridge or AI Kit pages |
| `get_vipmp_page` | Read a page, or one section of it |
| `list_vipmp_docs` | See every page there is |
| `get_vipmp_code_examples` | Get the code samples from a page |

**Look up the details**

| Tool | What it's for |
|---|---|
| `list_vipmp_endpoints` | See every API endpoint |
| `describe_vipmp_endpoint` | Get the fields, sample request, errors and release notes for one endpoint |
| `get_vipmp_schema` | See the fields of a resource, such as Customer or Address |
| `list_vipmp_error_codes` | Find out what an error code means and how to fix it |
| `list_vipmp_status_codes` | Find out what a status means, such as 1002 on an order |
| `list_vipmp_releases` | See what's new in production or the sandbox, and what's coming |

**Build and check requests**

| Tool | What it's for |
|---|---|
| `validate_vipmp_request` | Check a request body for typos, missing fields, wrong types and bad formats |
| `generate_vipmp_request` | Write the call for you in curl, PowerShell, Python or C# |

**Check the server itself**

| Tool | What it's for |
|---|---|
| `vipmp_server_info` | See which version you have, and how current its docs are |

A quick word on checking requests: Adobe doesn't publish a formal schema, so your request is compared with Adobe's own samples and field tables. That catches most mistakes, but a clean result isn't a promise that Adobe will accept it.

## Ready-made prompts

Your MCP client may also offer these as shortcuts.

**For everyday work**

| Prompt | What it does |
|---|---|
| `review_request_body` | Reviews a request before you send it |
| `debug_error_code` | Explains an error and how to fix it |
| `draft_order` | Helps you put an order together |
| `summarize_recent_changes` | Sums up what's changed, and why it matters to you |
| `check_feature_status` | Tells you if a feature is live, in the sandbox or still to come |
| `check_3yc_eligibility` | Walks through the 3-Year Commit rules for a customer |

**New to VIP Marketplace?** Start with `start_vipmp_learning`. Tell it what you'd like to do, and it will suggest one of these guided walkthroughs:

- `learn_customer_lifecycle`
- `learn_ordering_flow`
- `learn_3yc`
- `learn_subscriptions_and_renewals`
- `learn_returns_and_refunds`
- `learn_auth_and_sandbox`

## Good to know

### How it stays up to date

Every hour, a [GitHub workflow](.github/workflows/publish-content.yml) checks whether Adobe has changed the docs. If so, it publishes a fresh copy to this repository's [`content` branch](https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/tree/content). Your server looks there when it starts and once an hour after that, quietly in the background.

A copy of the docs also comes with the package, so it works offline too. To stop the updates and stay on the copy you have, set `VIPMP_DISABLE_CONTENT_UPDATES=1`.

### Your privacy

The server runs on your machine, and only contacts GitHub, to fetch new docs. It never calls Adobe's API and never asks for your credentials. Your questions and request bodies aren't sent anywhere by the server; they stay between you and your AI client.

### Where things are kept

Downloaded docs and the log file, `server.log`, are in:

- Windows: `%LOCALAPPDATA%\swo-adobe-vipm-docs-mcp`
- macOS: `~/Library/Caches/swo-adobe-vipm-docs-mcp`
- Linux: `~/.cache/swo-adobe-vipm-docs-mcp`

### Coming from 0.18 or earlier?

Quite a bit got simpler in 0.19. The tools for managing caches, sitemaps and indexes are gone, because there's nothing left to manage, and so are the SoftwareOne tips. If you have scripts that use `list_vipmp_releases`, its `api_changes` section is now called `production`. The [changelog](CHANGELOG.md) has the full list.

## Want to help?

Ideas, bug reports and pull requests are all welcome. [CONTRIBUTING.md](CONTRIBUTING.md) shows you around the code. If you've found a security problem, please follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

## The small print

Copyright © 2026 SoftwareOne AG, under the [Apache License 2.0](LICENSE). The documentation content is Adobe's, under the same license; see [NOTICE](NOTICE).

Adobe, Adobe VIP Marketplace, and related marks are trademarks of Adobe Inc. This project isn't affiliated with, endorsed by, or sponsored by Adobe Inc.
