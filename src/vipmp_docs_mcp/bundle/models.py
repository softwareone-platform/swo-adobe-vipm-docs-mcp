from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Self

# Bump only for changes an installed server could misread, such as a renamed or
# repurposed field. Adding a field is not one: servers ignore what they don't know.
# Each version is published under its own path, so older servers keep working.
FORMAT_VERSION = 1


class BundleFormatError(ValueError):
    """The bundle is not something this server can read."""


@dataclass
class Record:
    """Base for bundle records that tolerates fields added by newer builders."""

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> Self:
        """Build the record, ignoring keys this version does not know."""
        known = {spec.name for spec in dataclasses.fields(cls)}
        return cls(**{key: value for key, value in raw.items() if key in known})


@dataclass
class Page(Record):
    """One documentation page, as Markdown."""

    path: str
    title: str
    area: str
    markdown: str


@dataclass
class Endpoint(Record):
    """One API operation and the pages that document it, most relevant first."""

    method: str
    path: str
    pages: list[str]


@dataclass
class Field(Record):
    """One row of a parameter or property table."""

    name: str
    type: str = ""
    required: bool | None = None
    read_only: bool = False
    description: str = ""
    constraints: str = ""


@dataclass
class FieldTable(Record):
    """A parameter or property table, identified by its page and headings."""

    page: str
    section: list[str]
    fields: list[Field]

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> Self:
        """Build the table and its nested fields."""
        return super().from_mapping(
            {**raw, "fields": [Field.from_mapping(entry) for entry in raw["fields"]]}
        )


@dataclass
class RequestExample(Record):
    """A request body Adobe shows for an operation, as JSON text."""

    method: str
    path: str
    page: str
    section: list[str]
    body: str


@dataclass
class ErrorCode(Record):
    """One documented error code, or a reason code belonging to a parent code.

    ``endpoints`` holds ``METHOD /path`` strings, or ``*`` when any operation can fail
    this way. ``operations`` is Adobe's own wording.
    """

    code: str
    message: str
    page: str
    section: list[str]
    parent_code: str = ""
    operations: str = ""
    endpoints: list[str] = field(default_factory=list)
    http_status: str = ""
    response: str = ""
    resolution: str = ""


@dataclass
class StatusCode(Record):
    """One resource lifecycle status, such as 1000 for active."""

    code: str
    description: str
    resources: str
    page: str


@dataclass
class ValidationRule(Record):
    """Adobe's published format for a field; ``pattern`` is empty when it is prose."""

    field: str
    resource: str
    page: str
    pattern: str = ""
    notes: str = ""


@dataclass
class Release(Record):
    """One change announced in the release notes."""

    date: str
    stream: str
    title: str
    body: str
    page: str


@dataclass
class ContentBundle(Record):
    """Everything the server knows about the Adobe docs at one source commit."""

    format_version: int
    built_at: str
    source_commit: str
    source_committed_at: str
    pages: list[Page] = field(default_factory=list)
    endpoints: list[Endpoint] = field(default_factory=list)
    field_tables: list[FieldTable] = field(default_factory=list)
    error_codes: list[ErrorCode] = field(default_factory=list)
    status_codes: list[StatusCode] = field(default_factory=list)
    validation_rules: list[ValidationRule] = field(default_factory=list)
    releases: list[Release] = field(default_factory=list)
    request_examples: list[RequestExample] = field(default_factory=list)

    def to_mapping(self) -> dict[str, Any]:
        """Return the bundle as plain JSON-serialisable data."""
        return dataclasses.asdict(self)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> Self:
        """Build a bundle from parsed JSON.

        Args:
            raw: The decoded bundle document.

        Raises:
            BundleFormatError: If the version is unsupported or the data is malformed.
        """
        if not isinstance(raw, Mapping):
            raise BundleFormatError("bundle is not a JSON object")
        if raw.get("format_version") != FORMAT_VERSION:
            raise BundleFormatError(
                f"unsupported format_version {raw.get('format_version')!r}, want {FORMAT_VERSION}"
            )
        try:
            collections = {
                name: [record.from_mapping(entry) for entry in raw.get(name, [])]
                for name, record in _COLLECTIONS.items()
            }
            return super().from_mapping({**raw, **collections})
        except (AttributeError, KeyError, TypeError) as exc:
            raise BundleFormatError(f"malformed bundle: {exc!r}") from exc


@dataclass
class Manifest(Record):
    """Describes the published bundle, so servers can check for updates cheaply."""

    built_at: str
    source_commit: str
    sha256: str

    @classmethod
    def describe(cls, bundle: ContentBundle, content: bytes) -> Self:
        """Build the manifest for a serialised bundle."""
        return cls(bundle.built_at, bundle.source_commit, hashlib.sha256(content).hexdigest())

    def to_mapping(self) -> dict[str, Any]:
        """Return the manifest as plain JSON-serialisable data."""
        return dataclasses.asdict(self)


_COLLECTIONS: dict[str, type[Record]] = {
    "pages": Page,
    "endpoints": Endpoint,
    "field_tables": FieldTable,
    "error_codes": ErrorCode,
    "status_codes": StatusCode,
    "validation_rules": ValidationRule,
    "releases": Release,
    "request_examples": RequestExample,
}
COLLECTION_NAMES = tuple(_COLLECTIONS)
