from __future__ import annotations

import re
from collections import defaultdict

from vipmp_docs_mcp.bundle.models import Endpoint

from .markdown import Section, plain_text

_METHODS = "GET|POST|PATCH|PUT|DELETE"
_PATH = r"(?:https?://[^\s/]+|<[^>]*url[^>]*>|\{+[^}]*url[^}]*\}+)?(/?v3/[\w\-/<>{}]+)"
_INLINE = re.compile(rf"\b({_METHODS})\b[\s:]+{_PATH}", re.IGNORECASE)
_BARE_PATH = re.compile(_PATH, re.IGNORECASE)
_VERB = re.compile(rf"^({_METHODS})$", re.IGNORECASE)
_PARAMETER = re.compile(r"^(?:[<{].*|\d+)$")

# Shorthand in Adobe's prose for operations that only exist under a customer.
_CORRECTIONS = {
    "/v3/orders": "/v3/customers/{customer-id}/orders",
    "/v3/subscriptions/{subscription-id}": (
        "/v3/customers/{customer-id}/subscriptions/{subscription-id}"
    ),
}

# Pages that mention operations without being the reference for them.
_SECONDARY_PAGE = re.compile(
    r"/(release-notes|archive|error-codes|error-handling|faq|overview|sandbox|bridge|ai-kit)\b"
)

# How Adobe names the reference page for an operation, such as "create-order".
_REFERENCE_SLUG = {"GET": "/get-", "POST": "/create-", "PATCH": "/update-"}

_REFERENCE_BONUS = 3
_TABLE_SCORE = 6
_INTRO_SCORE = 5
_HEADING_SCORE = 3
_MENTION_SCORE = 1


class EndpointCollector:
    """Accumulates operations across pages and ranks the pages documenting each."""

    def __init__(self) -> None:
        self._scores: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))

    def add_page(self, page: str, sections: list[Section]) -> None:
        """Record every operation mentioned on a page outside code samples."""
        for section in sections:
            is_intro = section.level <= 1
            for operation in _in_tables(section):
                self._add(operation, page, _TABLE_SCORE if is_intro else _HEADING_SCORE)
            for operation in _in_text(section.heading):
                self._add(operation, page, _HEADING_SCORE)
            for operation in _in_text("\n".join(section.prose)):
                self._add(operation, page, _INTRO_SCORE if is_intro else _MENTION_SCORE)

    def endpoints(self) -> list[Endpoint]:
        """Return the operations sorted by path, each with its pages ranked."""
        return [
            Endpoint(method, path, sorted(scores, key=lambda page: (-scores[page], page)))
            for (method, path), scores in sorted(
                self._scores.items(), key=lambda entry: (entry[0][1], entry[0][0])
            )
        ]

    def _add(self, operation: tuple[str, str], page: str, score: int) -> None:
        weight = 0 if _SECONDARY_PAGE.search(page) else score
        if weight and _REFERENCE_SLUG.get(operation[0], "\0") in page:
            weight += _REFERENCE_BONUS
        scores = self._scores[operation]
        scores[page] = max(scores[page], weight)


def operations_in_line(line: str) -> list[tuple[str, str]]:
    """Return the ``(method, path)`` pairs in a line of prose or a table row."""
    text = plain_text(line)
    path = _BARE_PATH.search(text)
    method = next((cell for cell in map(str.strip, text.split("|")) if _VERB.match(cell)), None)
    return _in_text(line) or ([_operation(method, path.group(1))] if method and path else [])


def _in_text(text: str) -> list[tuple[str, str]]:
    return [_operation(method, path) for method, path in _INLINE.findall(plain_text(text))]


def _in_tables(section: Section) -> list[tuple[str, str]]:
    found = []
    for table in section.tables:
        if not {"endpoint", "path"} & set(table.headers):
            continue
        for row in table.rows:
            method = next((cell for cell in row if _VERB.match(cell)), None)
            path = next((match for cell in row if (match := _BARE_PATH.search(cell))), None)
            if method and path:
                found.append(_operation(method, path.group(1)))
    return found


def _operation(method: str, raw_path: str) -> tuple[str, str]:
    path = canonical_path(raw_path)
    return method.upper(), _CORRECTIONS.get(path, path)


def canonical_path(raw_path: str) -> str:
    """Normalise a path so differently written parameters compare equal.

    ``v3/customers/<customerId>/orders`` and ``/v3/customers/1005944528/orders`` both
    become ``/v3/customers/{customer-id}/orders``.
    """
    segments: list[str] = []
    for segment in raw_path.strip("/").split("/"):
        if _PARAMETER.match(segment) and segments:
            owner = "linked-membership" if segments[-1] == "enroll" else segments[-1]
            segments.append("{" + owner.removesuffix("s").replace("_", "-") + "-id}")
        else:
            segments.append(segment)
    return "/" + "/".join(segments)
