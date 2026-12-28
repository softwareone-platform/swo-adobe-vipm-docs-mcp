from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any

from vipmp_docs_mcp.bundle.models import Endpoint, RequestExample

from .endpoints import operations_in_line
from .markdown import Section, plain_text

_FENCE_OPEN = re.compile(r"^\s*(```|~~~)\s*(\w*)")
_REQUEST = re.compile(r"\brequest\b", re.IGNORECASE)
_RESPONSE = re.compile(r"\bresponse\b", re.IGNORECASE)
_STRING_OR_COMMENT = re.compile(r'("(?:[^"\\\n]|\\.)*")|//[^\n]*')
_RESPONSE_ONLY = {"links", "creationDate", "orderId"}
_WRITE_METHODS = {"POST", "PATCH", "PUT"}


def request_examples(
    page: str, sections: list[Section], endpoints: list[Endpoint]
) -> list[RequestExample]:
    """Extract the sample request bodies on a page and the operation each belongs to.

    A sample belongs to the write operation mentioned most recently above it, or else
    to the only write operation the page is the reference for.
    """
    primary = [
        (endpoint.method, endpoint.path)
        for endpoint in endpoints
        if endpoint.pages[0] == page and endpoint.method in _WRITE_METHODS
    ]
    operation = primary[0] if len(primary) == 1 else None
    found = []
    for section in sections:
        lead_in = section.heading
        lines = iter(section.lines)
        for line in lines:
            fence = _FENCE_OPEN.match(line)
            if fence:
                body = _parse_json_object(_read_block(lines, fence.group(1)))
                if body and operation and _is_request(body, lead_in, section.heading):
                    text = json.dumps(body, ensure_ascii=False, indent=2)
                    found.append(RequestExample(*operation, page, section.headings, text))
            elif line.strip():
                lead_in = plain_text(line)
                writes = [pair for pair in operations_in_line(line) if pair[0] in _WRITE_METHODS]
                operation = writes[-1] if writes else operation
    return found


def _read_block(lines: Iterator[str], marker: str) -> str:
    block = []
    for line in lines:
        if line.strip().startswith(marker):
            break
        block.append(line)
    return "\n".join(block)


def _is_request(body: dict[str, Any], lead_in: str, heading: str) -> bool:
    """Judge by fields only a response has, then the line above, then the heading."""
    if _RESPONSE_ONLY & body.keys() or body.keys() >= {"code", "message"}:
        return False
    for text in (lead_in, heading):
        request, response = _REQUEST.search(text), _RESPONSE.search(text)
        if bool(request) != bool(response):
            return bool(request)
    return False


def _parse_json_object(text: str) -> dict[str, Any] | None:
    """Parse a sample, allowing the comments and trailing commas Adobe uses."""
    uncommented = _STRING_OR_COMMENT.sub(lambda match: match.group(1) or "", text)
    try:
        parsed = json.loads(re.sub(r",(\s*[}\]])", r"\1", uncommented))
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None
