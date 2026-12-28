from __future__ import annotations

import re
from datetime import datetime

from vipmp_docs_mcp.bundle.models import Release

from .markdown import Section, plain_text

PRODUCTION = "production"
SANDBOX = "sandbox"
UPCOMING = "upcoming"

_DATE = re.compile(r"^([A-Z][a-z]+ \d{1,2})(?:st|nd|rd|th)? ?,? (\d{4})")
# Older entries sit under these headings, with the date above the title.
_STREAM_HEADINGS = {"api changes": PRODUCTION, "sandbox changes": SANDBOX}


def parse_releases(page: str, sections: list[Section]) -> list[Release]:
    """Parse a release-notes page.

    Adobe uses two layouts. Newer entries are ``## Title`` then ``### Date``; older ones
    are ``## API changes`` then ``### Date`` then ``#### Title``. A third layout, used for
    whole past years, is a table with one row per release.
    """
    if page.endswith("/upcoming-releases"):
        return _parse_upcoming(page, sections)
    releases = _parse_yearly_table(page, sections)
    current: Release | None = None
    date = ""
    for section in sections:
        if section.level < 2:
            continue
        top = section.headings[1] if len(section.headings) > 1 else section.heading
        stream = _STREAM_HEADINGS.get(top.lower())
        if section.level == 2:
            date, current = "", None
            continue
        parsed = parse_date(section.heading)
        if parsed:
            date = parsed
            title = top if stream is None else section.heading
            current = Release(date, stream or PRODUCTION, title, section.body, page)
            releases.append(current)
        elif date and stream and section.level == 4:
            current = Release(date, stream, section.heading, section.body, page)
            releases.append(current)
        elif current:
            current.body = _append(current.body, section)
    return [release for release in releases if release.body]


def parse_date(text: str) -> str:
    """Return the ISO date at the start of ``text``, or an empty string."""
    match = _DATE.match(text)
    if not match:
        return ""
    try:
        parsed = datetime.strptime(" ".join(match.groups()), "%B %d %Y")
    except ValueError:
        return ""
    return parsed.date().isoformat()


def _parse_upcoming(page: str, sections: list[Section]) -> list[Release]:
    releases: list[Release] = []
    for section in sections:
        if section.level == 2:
            releases.append(Release("", UPCOMING, section.heading, section.body, page))
        elif section.level > 2 and releases:
            releases[-1].body = _append(releases[-1].body, section)
    return releases


def _parse_yearly_table(page: str, sections: list[Section]) -> list[Release]:
    return [
        Release(
            parse_date(row[0]), PRODUCTION, plain_text(row[0]).replace("\n", ", "), row[1], page
        )
        for section in sections
        for table in section.tables
        if table.headers == ["documentation version", "release notes"]
        for row in table.rows
    ]


def _append(body: str, section: Section) -> str:
    return f"{body}\n\n{'#' * section.level} {section.heading}\n\n{section.body}".strip()
