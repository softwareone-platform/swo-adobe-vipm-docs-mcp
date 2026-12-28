import json

import pytest
from vipmp_content_builder.examples import request_examples
from vipmp_content_builder.markdown import parse_sections

from vipmp_docs_mcp.bundle.models import Endpoint

PAGE = "/vipmp/docs/x"


def extract(markdown, endpoints=()):
    found = request_examples(PAGE, parse_sections(markdown), list(endpoints))
    return [(example.method, example.path, json.loads(example.body)) for example in found]


def test_reads_samples_with_comments_and_trailing_commas():
    markdown = (
        "Use `POST /v3/reports`.\n\n## Request body\n\n```json\n"
        '{"url": "https://a", // note\n "items": [1, 2,],\n}\n```'
    )

    result = extract(markdown)

    assert result == [("POST", "/v3/reports", {"url": "https://a", "items": [1, 2]})]


def test_uses_the_nearest_write_operation_above():
    markdown = """
## Request
Use `POST /v3/reports`, then check with `GET /v3/reports/1`.
```json
{"a": 1}
```

| Endpoint | Method |
|---|---|
| `/v3/pricelist` | `POST` |

Sample request:
```json
{"b": 1}
```
"""

    result = extract(markdown)

    assert result == [("POST", "/v3/reports", {"a": 1}), ("POST", "/v3/pricelist", {"b": 1})]


def test_falls_back_to_the_operation_the_page_documents():
    endpoints = [Endpoint("POST", "/v3/reports", [PAGE]), Endpoint("GET", "/v3/reports", [PAGE])]

    result = extract('## Request\n\n```json\n{"a": 1}\n```', endpoints)

    assert result == [("POST", "/v3/reports", {"a": 1})]


@pytest.mark.parametrize(
    ("heading", "body"),
    [
        ("Response", '{"a": 1}'),
        ("Sample request and response", '{"a": 1}'),
        ("Request", '{"code": "1117", "message": "Bad"}'),
        ("Request", '{"links": {}}'),
        ("Request", "[1]"),
        ("Request", "not json"),
    ],
)
def test_skips_samples_that_are_not_request_bodies(heading, body):
    result = extract(f"# T\n\n`POST /v3/reports`\n\n## {heading}\n\n```json\n{body}\n```")

    assert result == []
