from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..logging_config import CACHE_DIR, get_logger
from .models import FORMAT_VERSION, BundleFormatError, ContentBundle, Manifest
from .search import SearchIndex

log = get_logger("bundle.store")

CONTENT_URL = (
    "https://raw.githubusercontent.com/softwareone-platform/swo-adobe-vipm-docs-mcp/"
    f"content/v{FORMAT_VERSION}"
)
BASELINE_PATH = Path(__file__).parent.parent / "data" / f"content-v{FORMAT_VERSION}.json"
CACHED_PATH = CACHE_DIR / f"content-v{FORMAT_VERSION}.json"
DISABLE_UPDATES_ENV = "VIPMP_DISABLE_CONTENT_UPDATES"
UPDATE_INTERVAL_SECONDS = 3600.0

# BundleFormatError and JSON decoding errors are ValueErrors. The rest come from a
# manifest that is valid JSON but not the expected shape.
_UPDATE_ERRORS = (httpx.HTTPError, OSError, ValueError, TypeError, AttributeError)
_TIMEOUT = httpx.Timeout(30.0, connect=5.0)


@dataclass(frozen=True, eq=False)
class Snapshot:
    """One bundle with its search index. Replaced as a whole, never modified."""

    bundle: ContentBundle
    search: SearchIndex
    origin: str


class ContentStore:
    """Holds the current content and replaces it when a newer bundle is published."""

    def __init__(
        self,
        baseline: Path = BASELINE_PATH,
        cached: Path = CACHED_PATH,
        url: str = CONTENT_URL,
    ) -> None:
        self._cached = cached
        self._url = url
        self._refreshing = threading.Lock()
        self._snapshot = _newest(baseline, cached)

    @property
    def snapshot(self) -> Snapshot:
        """The content to answer with. Take it once per request to stay consistent."""
        return self._snapshot

    def refresh(self) -> bool:
        """Switch to the published bundle if it is newer than the current one.

        Any failure leaves the current content in place, and is logged rather than raised.

        Returns:
            Whether the content was replaced.
        """
        with self._refreshing:
            try:
                return self._refresh()
            except _UPDATE_ERRORS as exc:
                log.warning("content update failed, keeping the current content: %s", exc)
                return False

    def _refresh(self) -> bool:
        with httpx.Client(timeout=_TIMEOUT) as client:
            manifest = Manifest.from_mapping(_get(client, f"{self._url}/manifest.json").json())
            if manifest.built_at <= self._snapshot.bundle.built_at:
                return False
            content = _get(client, f"{self._url}/content.json").content
        # The two files are cached separately by GitHub, so a mismatch is usually a
        # publish in progress and resolves by the next check.
        if hashlib.sha256(content).hexdigest() != manifest.sha256:
            raise BundleFormatError("downloaded bundle does not match its manifest")
        snapshot = _parse(content, "update")
        self._snapshot = snapshot
        log.info("content updated to Adobe commit %s", snapshot.bundle.source_commit)
        _write_atomically(self._cached, content)
        return True


def start_updates(
    store: ContentStore, interval: float = UPDATE_INTERVAL_SECONDS
) -> threading.Event | None:
    """Check for new content now and then every ``interval`` seconds, in the background.

    Returns:
        An event that stops the checks when set, or None if updates are disabled.
    """
    if os.environ.get(DISABLE_UPDATES_ENV, "").strip().lower() in {"1", "true", "yes", "on"}:
        log.info("content updates are disabled by %s", DISABLE_UPDATES_ENV)
        return None
    stop = threading.Event()

    def run() -> None:
        store.refresh()
        while not stop.wait(interval):
            store.refresh()

    threading.Thread(target=run, name="content-updates", daemon=True).start()
    return stop


def _newest(baseline: Path, cached: Path) -> Snapshot:
    shipped = _parse(baseline.read_bytes(), "package")
    try:
        downloaded = _parse(cached.read_bytes(), "update")
    except FileNotFoundError:
        return shipped
    except (OSError, ValueError) as exc:
        log.warning("ignoring the downloaded content: %s", exc)
        return shipped
    is_newer = downloaded.bundle.built_at > shipped.bundle.built_at
    return downloaded if is_newer else shipped


def _parse(content: bytes, origin: str) -> Snapshot:
    bundle = ContentBundle.from_mapping(json.loads(content))
    return Snapshot(bundle, SearchIndex(bundle.pages), origin)


def _get(client: httpx.Client, url: str) -> httpx.Response:
    return client.get(url).raise_for_status()


def _write_atomically(path: Path, content: bytes) -> None:
    """Write through a uniquely named file, as several servers may share the directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=path.name)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
        temporary.replace(path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
