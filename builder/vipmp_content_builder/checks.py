from __future__ import annotations

from vipmp_docs_mcp.bundle.models import COLLECTION_NAMES, ContentBundle

from .build import BuildReport

# Well below the counts at the time of writing, to catch a broken build when there is
# no previous bundle to compare with.
MINIMUM_COUNTS = {
    "pages": 100,
    "endpoints": 25,
    "field_tables": 80,
    "error_codes": 150,
    "status_codes": 10,
    "validation_rules": 3,
    "releases": 30,
    "request_examples": 15,
}
MAXIMUM_DROP = 0.1


def find_gaps(report: BuildReport) -> list[str]:
    """List content the builder could not use fully, for someone to look at.

    These don't stop publishing. The page text is complete either way, and holding back
    every other update until the builder is changed would cost users more.
    """
    gaps = [
        f"Table looks like API data but matches no known layout: {table}"
        for table in report.unrecognised_tables
    ]
    return gaps + [f"Page has no content: {page}" for page in report.empty_pages]


def find_problems(bundle: ContentBundle, previous: ContentBundle | None) -> list[str]:
    """List the reasons a bundle should not be published automatically.

    Args:
        bundle: The newly built bundle.
        previous: The bundle published now, if there is one.

    Returns:
        One message per problem; empty when the bundle is safe to publish.
    """
    problems = []
    for name in COLLECTION_NAMES:
        count = len(getattr(bundle, name))
        if count < MINIMUM_COUNTS[name]:
            problems.append(f"Only {count} {name}, expected at least {MINIMUM_COUNTS[name]}")
        before = len(getattr(previous, name)) if previous else 0
        if count < before * (1 - MAXIMUM_DROP):
            problems.append(f"{name} fell from {before} to {count}")
    return problems


def has_changed(bundle: ContentBundle, previous: ContentBundle | None) -> bool:
    """Report whether the content differs, ignoring when and from what it was built."""
    return previous is None or any(
        getattr(bundle, name) != getattr(previous, name) for name in COLLECTION_NAMES
    )
