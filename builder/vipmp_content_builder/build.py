from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from vipmp_docs_mcp.bundle.models import FORMAT_VERSION, ContentBundle, Page

from . import tables
from .endpoints import EndpointCollector
from .examples import request_examples
from .markdown import Section, front_matter_title, parse_sections, render_page
from .releases import parse_releases

PAGES_ROOT = Path("src/pages")
SITE_ROOT = "/vipmp"
_NAVIGATION = Path("config.md")
_AREAS = {
    "docs": "api",
    "sandbox": "sandbox",
    "bridge": "bridge",
    "marketplace-assistant": "bridge",
    "ai-kit": "ai-kit",
}


@dataclass
class BuildReport:
    """What the build could not use, for the publishing checks to judge."""

    unrecognised_tables: list[str] = field(default_factory=list)
    empty_pages: list[str] = field(default_factory=list)


def build_bundle(source: Path) -> tuple[ContentBundle, BuildReport]:
    """Build the content bundle from a checkout of Adobe's docs repository.

    Args:
        source: Root of the checkout.

    Returns:
        The bundle, and a report of content that was skipped or not understood.
    """
    commit, committed_at = _git(source, "log", "-1", "--format=%H %cI").split()
    bundle = ContentBundle(
        format_version=FORMAT_VERSION,
        built_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source_commit=commit,
        source_committed_at=committed_at,
    )
    report = BuildReport()
    collector = EndpointCollector()
    parsed: dict[str, list[Section]] = {}
    root = source / PAGES_ROOT
    for file in sorted(root.rglob("*.md")):
        relative = file.relative_to(root)
        if relative != _NAVIGATION:
            text = file.read_text(encoding="utf-8")
            path, sections = _add_page(bundle, report, collector, relative, text)
            parsed[path] = sections
    bundle.endpoints = collector.endpoints()
    # Needs every page's endpoints first, to know which page is the reference for each.
    for path, sections in parsed.items():
        bundle.request_examples.extend(request_examples(path, sections, bundle.endpoints))
    bundle.releases.sort(key=lambda release: release.date, reverse=True)
    return bundle, report


def site_path(relative: Path) -> str:
    """Return the live site path for a source file."""
    stem = relative.with_suffix("").as_posix().removesuffix("index").rstrip("/")
    return f"{SITE_ROOT}/{stem}".rstrip("/")


def _add_page(
    bundle: ContentBundle,
    report: BuildReport,
    collector: EndpointCollector,
    relative: Path,
    source: str,
) -> tuple[str, list[Section]]:
    path = site_path(relative)
    markdown = render_page(source, path, is_index=relative.stem == "index")
    sections = parse_sections(markdown)
    if not any(section.body for section in sections):
        report.empty_pages.append(path)
        return path, sections
    heading = next((section.heading for section in sections if section.level == 1), "")
    title = heading or front_matter_title(source) or path
    area = _AREAS.get(relative.parts[0], "general")
    bundle.pages.append(Page(path, title, area, markdown))
    collector.add_page(path, sections)
    if "/release-notes" in path:
        bundle.releases.extend(parse_releases(path, sections))
        return path, sections
    bundle.validation_rules.extend(tables.validation_rules(path, sections))
    for section in sections:
        bundle.field_tables.extend(tables.field_tables(path, section))
        bundle.error_codes.extend(tables.error_codes(path, section))
        bundle.status_codes.extend(tables.status_codes(path, section))
        report.unrecognised_tables.extend(
            f"{path} line {table.line}: {' | '.join(table.headers)}"
            for table in section.tables
            if tables.is_unrecognised(table)
        )
    return path, sections


def _git(source: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(source), *arguments], capture_output=True, text=True, check=True
    )
    return completed.stdout.strip()
