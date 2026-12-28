from __future__ import annotations

import difflib
import json
import re
from collections.abc import Iterable, Iterator
from typing import Any

from .bundle.models import ContentBundle, Endpoint, ErrorCode, Field, FieldTable, Page

RESOURCES_PAGE = "/vipmp/docs/references/resources"
ALL_OPERATIONS = "*"

_OPERATION = re.compile(r"^\s*(GET|POST|PATCH|PUT|DELETE)\s+(\S+)\s*$", re.IGNORECASE)
_SITE = re.compile(r"^https?://[^/]+")
_HEADING_NOISE = re.compile(r"\s*\((?:top-level resource)\)|\s+object$", re.IGNORECASE)
_PARAMETERS = re.compile(r"\b(query|path) param", re.IGNORECASE)
_NOT_A_BODY = re.compile(r"\b(header|query|path|response)\b", re.IGNORECASE)


class LookupFailedError(LookupError):
    """Nothing in the docs matches; the message suggests what does."""


class Catalog:
    """Answers questions about one content bundle."""

    def __init__(self, bundle: ContentBundle) -> None:
        self.bundle = bundle
        self._pages = {page.path: page for page in bundle.pages}

    def page(self, path: str) -> Page:
        """Find a page by its path, or by a link to it.

        Raises:
            LookupFailedError: If there is no such page.
        """
        wanted = _SITE.sub("", path.strip()).split("#")[0].split("?")[0]
        wanted = "/" + wanted.strip("/").removesuffix(".md").removesuffix("/index")
        for candidate in (wanted, f"/vipmp{wanted}", f"/vipmp/docs{wanted}"):
            if candidate in self._pages:
                return self._pages[candidate]
        similar = difflib.get_close_matches(wanted, self._pages, n=5, cutoff=0.5)
        raise LookupFailedError(_not_found(f"No page at `{path}`.", similar, "list_vipmp_docs"))

    def endpoint(self, operation: str) -> Endpoint:
        """Find an endpoint from ``METHOD /path``, where the path may contain real IDs.

        Raises:
            LookupFailedError: If the text is not an operation or is not documented.
        """
        match = _OPERATION.match(operation)
        if not match:
            raise LookupFailedError(
                f"`{operation}` is not an operation. Use 'METHOD /path', such as "
                "'POST /v3/customers'."
            )
        method, segments = match.group(1).upper(), split_path(match.group(2))
        for endpoint in self.bundle.endpoints:
            if endpoint.method == method and _same_path(split_path(endpoint.path), segments):
                return endpoint
        known = [operation_name(endpoint) for endpoint in self.bundle.endpoints]
        wanted = f"{method} /{'/'.join(segments)}"
        similar = difflib.get_close_matches(wanted, known, n=5, cutoff=0.4)
        message = f"`{wanted}` is not a documented endpoint."
        raise LookupFailedError(_not_found(message, similar, "list_vipmp_endpoints"))

    def reference_page(self, endpoint: Endpoint) -> Page:
        """Return the page that best documents an endpoint."""
        return self._pages[endpoint.pages[0]]

    def errors(self, endpoint: Endpoint) -> list[ErrorCode]:
        """Return the errors documented for an endpoint, leaving out repeats."""
        wanted = {operation_name(endpoint), ALL_OPERATIONS}
        return distinct_errors(
            error for error in self.bundle.error_codes if wanted & set(error.endpoints)
        )

    def request_samples(self, endpoint: Endpoint) -> list[dict[str, Any]]:
        """Return Adobe's sample bodies for an endpoint, the most usable first.

        Samples from the reference page lead, except those that list alternatives in a
        value, such as ``"NEW | RETURN"``, which can't be sent as they are.
        """
        samples = [
            sample
            for sample in self.bundle.request_examples
            if (sample.method, sample.path) == (endpoint.method, endpoint.path)
        ]
        samples.sort(key=lambda sample: (" | " in sample.body, sample.page != endpoint.pages[0]))
        return [json.loads(sample.body) for sample in samples]

    def request_fields(self, endpoint: Endpoint) -> list[Field]:
        """Return the body fields documented on an endpoint's own reference page.

        Only pages about a single write operation qualify, because on the others there is
        no telling which operation a table belongs to.
        """
        page = endpoint.pages[0]
        writes = [
            other
            for other in self.bundle.endpoints
            if other.method != "GET" and other.pages[0] == page
        ]
        if writes != [endpoint]:
            return []
        return [
            field
            for table in self.bundle.field_tables
            if table.page == page and _describes_request_body(table)
            for field in table.fields
        ]

    def query_tables(self, endpoint: Endpoint) -> list[FieldTable]:
        """Return the query and path parameter tables on an endpoint's reference page."""
        return [
            table
            for table in self.bundle.field_tables
            if table.page == endpoint.pages[0] and _PARAMETERS.search(" ".join(table.section[1:]))
        ]

    def resources(self) -> dict[str, FieldTable]:
        """Return the tables of the resources reference by resource name."""
        return {
            _HEADING_NOISE.sub("", table.section[-1]).strip(): table
            for table in self.bundle.field_tables
            if table.page == RESOURCES_PAGE and len(table.section) > 1
        }


def operation_name(endpoint: Endpoint) -> str:
    """Return ``METHOD /path`` for an endpoint."""
    return f"{endpoint.method} {endpoint.path}"


def distinct_errors(errors: Iterable[ErrorCode]) -> list[ErrorCode]:
    """Drop errors that repeat on several pages, keeping the most detailed, by code."""
    found: dict[tuple[str, str, str], ErrorCode] = {}
    for error in sorted(errors, key=lambda error: len(error.resolution)):
        found[error.parent_code, error.code, " ".join(error.message.split())] = error
    return sorted(found.values(), key=lambda error: (error.parent_code or error.code, error.code))


def split_path(path: str) -> list[str]:
    """Split an API path into segments, ignoring any host, query and outer slashes."""
    return _SITE.sub("", path).split("?")[0].strip("/").split("/")


def contents(page: Page) -> Iterator[tuple[int, str, int]]:
    """Yield the level, text and line number of each heading on a page."""
    fenced = False
    for number, line in enumerate(page.markdown.splitlines()):
        fenced ^= line.lstrip().startswith("```")
        heading = None if fenced else re.match(r"(#{1,6})\s+(.+)", line)
        if heading:
            yield len(heading.group(1)), heading.group(2).strip(), number


def _same_path(template: list[str], segments: list[str]) -> bool:
    return len(template) == len(segments) and all(
        known.startswith("{") or known == given
        for known, given in zip(template, segments, strict=True)
    )


def _describes_request_body(table: FieldTable) -> bool:
    headings = " ".join(table.section[1:])
    return "request" in headings.lower() and not _NOT_A_BODY.search(headings)


def _not_found(message: str, similar: list[str], tool: str) -> str:
    if not similar:
        return f"{message} Use `{tool}` to see what is documented."
    return "\n".join([f"{message} Similar:", *(f"- `{name}`" for name in similar)])
