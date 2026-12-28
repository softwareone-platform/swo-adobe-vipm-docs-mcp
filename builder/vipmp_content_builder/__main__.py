from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from vipmp_docs_mcp.bundle.models import (
    COLLECTION_NAMES,
    FORMAT_VERSION,
    BundleFormatError,
    ContentBundle,
    Manifest,
)

from .build import build_bundle
from .checks import find_gaps, find_problems, has_changed


def main() -> int:
    """Build, check and write the content bundle.

    Returns:
        0 when the bundle is written or unchanged, 1 when a check failed.
    """
    parser = argparse.ArgumentParser(prog="vipmp_content_builder")
    parser.add_argument("--source", type=Path, required=True, help="checkout of AdobeDocs/VIPMP")
    parser.add_argument("--output", type=Path, required=True, help="directory to write into")
    parser.add_argument("--previous", type=Path, help="content.json that is published now")
    parser.add_argument("--accept-drops", action="store_true", help="allow counts to fall sharply")
    options = parser.parse_args()

    bundle, report = build_bundle(options.source)
    previous = _load_previous(options.previous)
    for name in COLLECTION_NAMES:
        before = f" (was {len(getattr(previous, name))})" if previous else ""
        print(f"{name}: {len(getattr(bundle, name))}{before}")

    gaps = find_gaps(report)
    if gaps:
        print("\n".join(["", "Needs attention:", *(f"- {gap}" for gap in gaps)]))
    problems = find_problems(bundle, None if options.accept_drops else previous)
    if problems:
        print("\n".join(["", "Not publishing:", *(f"- {problem}" for problem in problems)]))
        return 1

    print()
    changed = has_changed(bundle, previous)
    if changed:
        _write(bundle, options.output / f"v{FORMAT_VERSION}")
    print("changed" if changed else "unchanged")
    if github_output := os.environ.get("GITHUB_OUTPUT"):
        with Path(github_output).open("a", encoding="utf-8") as stream:
            stream.write(
                f"changed={str(changed).lower()}\n"
                f"gaps={str(bool(gaps)).lower()}\n"
                f"commit={bundle.source_commit}\n"
            )
    return 0


def _load_previous(path: Path | None) -> ContentBundle | None:
    if path is None or not path.exists():
        return None
    try:
        return ContentBundle.from_mapping(json.loads(path.read_text(encoding="utf-8")))
    except (BundleFormatError, json.JSONDecodeError) as exc:
        print(f"ignoring the published bundle: {exc}")
        return None


def _write(bundle: ContentBundle, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    content = json.dumps(bundle.to_mapping(), ensure_ascii=False, indent=1).encode()
    manifest = json.dumps(Manifest.describe(bundle, content).to_mapping(), indent=1).encode()
    (directory / "content.json").write_bytes(content)
    (directory / "manifest.json").write_bytes(manifest)


if __name__ == "__main__":
    sys.exit(main())
