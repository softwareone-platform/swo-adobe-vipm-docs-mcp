from pathlib import Path

from vipmp_docs_mcp.bundle.store import ContentStore


def shipped_store():
    return ContentStore(cached=Path("does-not-exist.json"))
