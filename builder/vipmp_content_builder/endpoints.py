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
            for table in section.tables:
                self._add_table(page, section, table.headers, table.rows)
            for method, path in _INLINE.findall(plain_text(section.heading)):
                self._add(method, path, page, _HEADING_SCORE)
            is_intro = section.level <= 1
            for method, path in _INLINE.findall(plain_text("\n".join(section.prose))):
                self._add(method, path, page, _INTRO_SCORE if is_intro else _MENTION_SCORE)

    def endpoints(self) -> list[Endpoint]:
        """Return the operations sorted by path, each with its pages ranked."""
        return [
            Endpoint(method, path, sorted(scores, key=lambda page: (-scores[page], page)))
            for (method, path), scores in sorted(
                self._scores.items(), key=lambda entry: (entry[0][1], entry[0][0])
            )
        ]

    def _add_table(
        self, page: str, section: Section, headers: list[str], rows: list[list[str]]
    ) -> None:
        if not {"endpoint", "path"} & set(headers):
            return
        score = _TABLE_SCORE if section.level <= 1 else _HEADING_SCORE
        for row in rows:
            method = next((cell for cell in row if _VERB.match(cell)), None)
            path = next((match for cell in row if (match := _BARE_PATH.search(cell))), None)
            if method and path:
                self._add(method, path.group(1), page, score)

    def _add(self, method: str, raw_path: str, page: str, score: int) -> None:
        path = canonical_path(raw_path)
        method = method.upper()
        scores = self._scores[method, _CORRECTIONS.get(path, path)]
        weight = 0 if _SECONDARY_PAGE.search(page) else score
        if weight and _REFERENCE_SLUG.get(method, "\0") in page:
            weight += _REFERENCE_BONUS
        scores[page] = max(scores[page], weight)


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
