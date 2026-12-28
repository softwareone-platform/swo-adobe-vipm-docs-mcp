from __future__ import annotations

import difflib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import regex

from .bundle.models import Endpoint, Field, ValidationRule
from .catalog import Catalog

_MAX_DEPTH = 8

_ROOT_RESOURCES = {
    "customers": "Customer",
    "deployments": "Deployment",
    "orders": "Order",
    "resellers": "Reseller",
    "subscriptions": "Subscription",
}
# Property names whose resource table goes by a different name.
_RESOURCE_ALIASES = {"contacts": "contact", "lineitems": "lineitem"}

_LENGTH_LIMIT = re.compile(r"\b(max|min):?\s*([\d,]+)\s+char", re.IGNORECASE)
_EXACT_LENGTH = re.compile(r"^(\d+)(?:\s+or\s+(\d+))?\s+characters$", re.IGNORECASE)
_VALUE_LIMIT = re.compile(r"\b(max|min):?\s*([\d,]+)(?=\s*$)", re.IGNORECASE | re.MULTILINE)
_ITEM_LIMIT = re.compile(r"\b(max|min):?\s*([\d,]+|one)\s+(?:item|contact)", re.IGNORECASE)
_NESTED_NAME = re.compile(r"\s*→\s*|\.")
_REGEX_TIMEOUT_SECONDS = 1.0


class Level(StrEnum):
    """How sure we are that something is wrong."""

    ERROR = "error"
    WARNING = "warning"
    NOTE = "note"


@dataclass(frozen=True)
class Issue:
    """One finding about a request body."""

    level: Level
    path: str
    message: str


@dataclass
class _Node:
    """What the docs say about one position in the body."""

    documented: Field | None = None
    is_required: bool = False
    kinds: set[str] = field(default_factory=set)
    resource: str = ""
    in_sample: bool = False
    children: dict[str, _Node] = field(default_factory=dict)

    def child(self, name: str) -> _Node:
        return self.children.setdefault(name, _Node())

    def accepted_kinds(self) -> set[str]:
        """JSON types to allow; Adobe's tables and samples disagree on some."""
        documented = _documented_kind(self.documented)
        return self.kinds | ({documented} if documented else set())

    def accepts(self, value: Any) -> bool:
        accepted, actual = self.accepted_kinds(), _kind_of(value)
        is_number = actual == "integer" and "number" in accepted
        return not accepted or actual in accepted or actual == "null" or is_number


class RequestValidator:
    """Checks request bodies against the samples and field tables Adobe publishes."""

    def __init__(self, catalog: Catalog) -> None:
        self._catalog = catalog
        self._resources = {
            _key(name): (name, table.fields) for name, table in catalog.resources().items()
        }

    def is_documented(self, endpoint: Endpoint) -> bool:
        """Report whether there is anything to check this endpoint's body against."""
        return bool(
            self._catalog.request_samples(endpoint) or self._catalog.request_fields(endpoint)
        )

    def validate(self, endpoint: Endpoint, body: dict[str, Any]) -> list[Issue]:
        """Compare a body with the documentation.

        Args:
            endpoint: The operation the body is for.
            body: The decoded request body.

        Returns:
            The findings, most serious first. An empty list means nothing contradicts the
            docs, not that Adobe will accept the request.
        """
        root = self._document(endpoint, body)
        issues = list(self._check_object(root, body, ""))
        if endpoint.method != "PATCH":
            usual = _common(_comparable(self._catalog.request_samples(endpoint), body))
            issues.extend(self._missing(root, usual, body, ""))
        order = list(Level)
        return sorted(issues, key=lambda issue: order.index(issue.level))

    def _document(self, endpoint: Endpoint, body: dict[str, Any]) -> _Node:
        """Merge the samples, request tables and resource tables into one tree."""
        collection = [part for part in endpoint.path.split("/") if not part.startswith("{")][-1]
        root = _Node(resource=_ROOT_RESOURCES.get(collection, ""))
        for sample in self._catalog.request_samples(endpoint):
            _add_sample(root, sample)
        for documented in self._catalog.request_fields(endpoint):
            node = root
            for name in _NESTED_NAME.split(documented.name.replace("[]", "")):
                node = node.child(name.strip())
            node.documented = documented
            node.is_required = documented.required is True
        self._add_resource_fields(root, body, 0)
        return root

    def _add_resource_fields(self, node: _Node, value: Any, depth: int) -> None:
        """Fill in fields from the resource tables, following the shape of the body.

        Those tables cover requests and responses alike, so what they call required is
        ignored: it often applies to only one kind of request.
        """
        if isinstance(value, list):
            for item in value:
                self._add_resource_fields(node, item, depth)
        if not isinstance(value, dict) or depth > _MAX_DEPTH:
            return
        name, fields = self._resources.get(_key(node.resource), ("", []))
        node.resource = name
        for documented in fields:
            child = node
            for part in _NESTED_NAME.split(documented.name.replace("[]", "")):
                child = child.child(part.strip())
            child.documented = child.documented or documented
        for key, item in value.items():
            if key in node.children:
                child = node.children[key]
                child.resource = child.resource or self._resource_name(key, child.documented)
                self._add_resource_fields(child, item, depth + 1)

    def _resource_name(self, key: str, documented: Field | None) -> str:
        """Find the resource a property holds, from its documented type or its name."""
        type_words = re.sub(
            r"\b(array|list|of|resources?|objects?)\b",
            "",
            documented.type if documented else "",
            flags=re.IGNORECASE,
        )
        alias = _RESOURCE_ALIASES.get(_key(key), key)
        return next(
            (name for name in (type_words, alias) if _key(name) in self._resources),
            "",
        )

    def _check_object(self, node: _Node, body: dict[str, Any], prefix: str) -> Iterator[Issue]:
        for name, value in body.items():
            path = f"{prefix}{name}"
            known = node.children.get(name)
            if known is None:
                yield _unknown(name, path, node)
                continue
            yield from self._check_value(known, value, path, node.resource)

    def _check_value(self, node: _Node, value: Any, path: str, resource: str) -> Iterator[Issue]:
        documented = node.documented
        if documented and documented.read_only and not node.in_sample:
            yield Issue(Level.WARNING, path, "Documented as read-only, so leave it out.")
        if not node.accepts(value):
            level = Level.ERROR if _documented_kind(documented) else Level.WARNING
            names = " or ".join(sorted(node.accepted_kinds()))
            yield Issue(level, path, f"Is {_kind_of(value)}, but Adobe documents {names}.")
            return
        if documented:
            yield from _check_limits(documented, value, path)
        if isinstance(value, str):
            yield from self._check_pattern(path, resource, value)
        items = value if isinstance(value, list) else [value]
        for index, item in enumerate(items):
            if isinstance(item, dict) and node.children:
                suffix = f"[{index}]" if isinstance(value, list) else ""
                yield from self._check_object(node, item, f"{path}{suffix}.")

    def _check_pattern(self, path: str, resource: str, value: str) -> Iterator[Issue]:
        name = path.rpartition(".")[2]
        for rule in self._catalog.bundle.validation_rules:
            is_match = rule.field == name and _key(rule.resource) == _key(resource)
            if is_match and rule.pattern and not _matches(rule, value):
                yield Issue(Level.ERROR, path, f"Does not match Adobe's format `{rule.pattern}`.")

    def _missing(self, node: _Node, usual: Any, value: Any, prefix: str) -> Iterator[Issue]:
        """Report required fields, and fields that every comparable sample includes."""
        if isinstance(value, list):
            for index, item in enumerate(value):
                yield from self._missing(node, usual, item, f"{prefix[:-1]}[{index}].")
        if not isinstance(value, dict):
            return
        for name, known in node.children.items():
            expected = usual.get(name) if isinstance(usual, dict) else None
            if name in value:
                if known.accepts(value[name]):
                    yield from self._missing(known, expected, value[name], f"{prefix}{name}.")
            elif known.is_required:
                yield Issue(Level.ERROR, f"{prefix}{name}", "Required, but missing.")
            elif expected is not None and not _is_optional(known.documented):
                message = "Missing. Adobe's samples for this request always include it."
                yield Issue(Level.WARNING, f"{prefix}{name}", message)


def _comparable(samples: list[dict[str, Any]], body: dict[str, Any]) -> list[dict[str, Any]]:
    """Leave out samples for a different kind of order."""
    if "orderType" not in body:
        return samples
    return [sample for sample in samples if sample.get("orderType") == body["orderType"]]


def _common(values: list[Any]) -> Any:
    """Reduce samples to the structure they all share, treating a list as its items.

    Returns:
        Nested dictionaries of the shared properties, or an empty one for other values.
    """
    values = [item for value in values for item in (value if isinstance(value, list) else [value])]
    if not values or not all(isinstance(value, dict) for value in values):
        return {}
    shared = [name for name in values[0] if all(name in value for value in values)]
    return {name: _common([value[name] for value in values]) for name in shared}


def _add_sample(node: _Node, sample: dict[str, Any]) -> None:
    for name, value in sample.items():
        child = node.child(name)
        child.in_sample = True
        child.kinds |= {_kind_of(value)} - {"null"}
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, dict):
                _add_sample(child, item)


def _unknown(name: str, path: str, node: _Node) -> Issue:
    similar = difflib.get_close_matches(name, node.children, n=1, cutoff=0.7)
    hint = f" Did you mean `{similar[0]}`?" if similar else ""
    return Issue(Level.WARNING, path, f"Not in Adobe's docs for this request.{hint}")


def _is_optional(documented: Field | None) -> bool:
    if documented is None:
        return False
    return documented.required is False or documented.description.lower().startswith("optional")


def _kind_of(value: Any) -> str:
    if value is None:
        return "null"
    kinds = {bool: "boolean", int: "integer", float: "number", str: "string", list: "array"}
    return kinds.get(type(value), "object")


def _documented_kind(documented: Field | None) -> str:
    """Reduce a documented type such as "String (Enum)" to a JSON type, if it is clear."""
    text = documented.type.lower() if documented else ""
    if " or " in text:
        return ""
    if "array" in text or "list" in text:
        return "array"
    if re.search(r"\b(string|date|datetime|enum)\b", text):
        return "string"
    if "boolean" in text:
        return "boolean"
    if re.search(r"\b(integer|int|long)\b", text):
        return "integer"
    if re.search(r"\b(number|decimal|double|float)\b", text):
        return "number"
    return ""


def _check_limits(documented: Field, value: Any, path: str) -> Iterator[Issue]:
    limits = documented.constraints
    if isinstance(value, str):
        exact = _EXACT_LENGTH.match(limits)
        if exact and len(value) not in {int(size) for size in exact.groups() if size}:
            yield Issue(Level.ERROR, path, f"Has {len(value)} characters, expected {limits}.")
        yield from _outside(_LENGTH_LIMIT, limits, len(value), path, " characters")
    elif isinstance(value, list):
        yield from _outside(_ITEM_LIMIT, limits, len(value), path, " items")
    elif isinstance(value, int | float) and not isinstance(value, bool):
        yield from _outside(_VALUE_LIMIT, limits, value, path, "")


def _outside(
    pattern: re.Pattern[str], limits: str, size: float, path: str, unit: str
) -> Iterator[Issue]:
    for bound, number in pattern.findall(limits):
        limit = 1 if number.lower() == "one" else int(number.replace(",", ""))
        is_maximum = bound.lower() == "max"
        if size > limit if is_maximum else size < limit:
            word = "maximum" if is_maximum else "minimum"
            yield Issue(Level.ERROR, path, f"Has {size}{unit}, but the {word} is {limit}.")


def _matches(rule: ValidationRule, value: str) -> bool:
    try:
        return bool(regex.fullmatch(rule.pattern, value, timeout=_REGEX_TIMEOUT_SECONDS))
    except (regex.error, TimeoutError):
        return True


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def parse_body(text: str) -> dict[str, Any]:
    """Decode a request body.

    Raises:
        ValueError: If the text is not a JSON object.
    """
    try:
        body = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"The body is not valid JSON: {exc}") from exc
    if not isinstance(body, dict):
        raise ValueError(f"The body must be a JSON object, not {_kind_of(body)}.")
    return body
