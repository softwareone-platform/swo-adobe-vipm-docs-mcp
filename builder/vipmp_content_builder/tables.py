from __future__ import annotations

import re

from vipmp_docs_mcp.bundle.models import (
    ErrorCode,
    Field,
    FieldTable,
    StatusCode,
    ValidationRule,
)

from .endpoints import canonical_path
from .markdown import Section, Table
from .operations import resolve_operations

_CODE_VALUE = re.compile(r"\b\d{4}\b|\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
_PARENT_CODE = re.compile(r"^(\d{4})\b")
_OPERATION = re.compile(r"\b(GET|POST|PATCH|PUT|DELETE)\s*(/?v3/\S+)")
_READ_ONLY = re.compile(r"\s*\(\s*read[ -]?only\s*\)\s*", re.IGNORECASE)

# "Required for returns" and the like depend on the request, so they don't count.
_ALWAYS_REQUIRED = re.compile(r"required\b(?!\s+(?:for|if|in|only|when)\b)", re.IGNORECASE)

_NAME = (
    "property",
    "property name",
    "field",
    "parameter",
    "parameters",
    "param",
    "parameter name",
    "query params name",
    "name",
    "column",
)
_TYPE = ("type", "data type", "json type")
_REQUIRED = (
    "required",
    "not null",
    "mandatory",
    "mandatory?",
    "is mandatory?",
    "is it mandatory?",
)
_VALUES = ("range/limits", "values", "parameter value")
_ERROR = ("error code", "error codes", "reason_code", "code")
_MESSAGE = (
    "message",
    "error message",
    "message or meaning",
    "error",
    "error reason",
    "reason",
    "description",
    "condition",
)
_DETAIL = ("when", "description", "cause/resolution", "action required")
_OPERATIONS = ("applicable api calls", "applicable operations", "applicable apis")
_HTTP_STATUS = ("http status code", "http status", "http code")

# Words that mark a table as API data. One that carries any of these but matches no
# extractor means Adobe introduced a layout we would otherwise drop silently.
_STRUCTURED = re.compile(
    r"error code|reason_code|endpoint|\bmethod\b|data type|regular expression|mandatory"
)
_REVIEWED_PLAIN = {
    ("propensity type", "reason code", "description", "underlying data type"),
}


def is_unrecognised(table: Table) -> bool:
    """Report whether a table looks like API data but matches no known layout."""
    if tuple(table.headers[:4]) in _REVIEWED_PLAIN:
        return False
    if not any(_STRUCTURED.search(header) for header in table.headers):
        return False
    return not (
        _is_error_table(table)
        or _is_field_table(table)
        or _is_validation_table(table)
        or _is_endpoint_table(table)
    )


def error_codes(page: str, section: Section) -> list[ErrorCode]:
    """Extract error and reason codes from a section's tables."""
    parent = _PARENT_CODE.match(section.heading)
    found: list[ErrorCode] = []
    for table in filter(_is_error_table, section.tables):
        for row in table.rows:
            message_column = table.column(*_MESSAGE)
            details = [
                row[column]
                for name in _DETAIL
                if (column := table.column(name)) is not None and column != message_column
            ]
            found.extend(
                ErrorCode(
                    code=code,
                    message=_cell(table, row, *_MESSAGE),
                    page=page,
                    section=section.headings,
                    parent_code=parent.group(1) if parent and not code.isdigit() else "",
                    operations=_cell(table, row, *_OPERATIONS),
                    endpoints=_endpoints(table, row),
                    http_status=_cell(table, row, *_HTTP_STATUS),
                    response=_cell(table, row, "error response"),
                    resolution="\n".join(filter(None, details)),
                )
                for code in _CODE_VALUE.findall(_cell(table, row, *_ERROR))
            )
    return found


def field_tables(page: str, section: Section) -> list[FieldTable]:
    """Extract parameter and property tables from a section."""
    return [
        FieldTable(
            page=page,
            section=section.headings,
            fields=[_field(table, row) for row in table.rows if _cell(table, row, *_NAME)],
        )
        for table in section.tables
        if _is_field_table(table)
    ]


def status_codes(page: str, section: Section) -> list[StatusCode]:
    """Extract resource lifecycle statuses, as opposed to HTTP status codes."""
    return [
        StatusCode(
            code=_cell(table, row, "status code"),
            description=_cell(table, row, "description"),
            # Adobe omits a comma for some rows, inventing a "Subscription Transfer" resource.
            resources=_cell(table, row, "applicable resources").replace(
                "Subscription Transfer", "Subscription, Transfer"
            ),
            page=page,
        )
        for table in section.tables
        if {"status code", "applicable resources"} <= set(table.headers)
        for row in table.rows
    ]


def validation_rules(page: str, sections: list[Section]) -> list[ValidationRule]:
    """Extract field formats, following references to named patterns in code samples."""
    text = "\n".join(line for section in sections for line in section.lines)
    named = dict(re.findall(r'^(\w+)_REGEX\s*=\s*"(\^.*\$)";', text, re.MULTILINE))
    rules = []
    for table in (table for section in sections for table in section.tables):
        if not _is_validation_table(table):
            continue
        column = next(i for i, name in enumerate(table.headers) if "regular expression" in name)
        for row in table.rows:
            published = row[column]
            notes = [_cell(table, row, "notes")]
            if not published.startswith("^"):
                notes.insert(0, published)
                follows = "following section" in published and "NAME" in named
                published = named["NAME"] if follows else ""
            rules.append(
                ValidationRule(
                    field=_cell(table, row, "field name"),
                    resource=_cell(table, row, "resource/object"),
                    page=page,
                    pattern=_unescape_java(published),
                    notes="\n".join(filter(None, notes)),
                )
            )
    return rules


def _field(table: Table, row: list[str]) -> Field:
    raw_name = _cell(table, row, *_NAME)
    type_lines = _cell(table, row, *_TYPE).splitlines()
    qualifiers = " ".join(type_lines[1:]).lower()
    description = _cell(table, row, "description", "purpose")
    default = _cell(table, row, "default", "default value")
    constraints = [_cell(table, row, *_VALUES), f"Default: {default}" if default else ""]
    return Field(
        name=_READ_ONLY.sub("", raw_name).strip(),
        type=_READ_ONLY.sub("", type_lines[0]).strip() if type_lines else "",
        required=_required(_cell(table, row, *_REQUIRED), qualifiers, description),
        read_only=bool(_READ_ONLY.search(raw_name) or "read" in qualifiers),
        description=description,
        constraints="\n".join(filter(None, constraints)),
    )


def _required(flag: str, qualifiers: str, description: str) -> bool | None:
    """Read the required column, falling back to markers Adobe puts in other cells."""
    answer = flag.lower()
    if answer.startswith(("yes", "true", "required")):
        return True
    if answer.startswith(("no", "false", "optional")):
        return False
    if "optional" in qualifiers:
        return False
    if "required" in qualifiers or _ALWAYS_REQUIRED.match(description):
        return True
    return None


def _endpoints(table: Table, row: list[str]) -> list[str]:
    """Return the operations an error applies to, however the table expresses them."""
    explicit = [
        f"{method} {canonical_path(path)}"
        for method, path in _OPERATION.findall(_cell(table, row, "endpoint"))
    ]
    return explicit or resolve_operations(_cell(table, row, *_OPERATIONS))


def _unescape_java(pattern: str) -> str:
    """Turn a Java string literal's body into the regular expression it denotes."""
    return re.sub(r"\\(.)", r"\1", pattern)


def _cell(table: Table, row: list[str], *names: str) -> str:
    column = table.column(*names)
    return "" if column is None else row[column]


def _is_error_table(table: Table) -> bool:
    return table.column(*_ERROR) is not None and table.column(*_MESSAGE) is not None


def _is_field_table(table: Table) -> bool:
    described = table.column(*_TYPE, *_REQUIRED, "description") is not None
    return table.column(*_NAME) is not None and described and not _is_error_table(table)


def _is_validation_table(table: Table) -> bool:
    has_pattern = any("regular expression" in header for header in table.headers)
    return "field name" in table.headers and has_pattern


def _is_endpoint_table(table: Table) -> bool:
    return any("endpoint" in header or header == "path" for header in table.headers)
