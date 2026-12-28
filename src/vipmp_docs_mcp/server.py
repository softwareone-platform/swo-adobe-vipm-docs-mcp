from __future__ import annotations

import platform
from collections.abc import Callable, Iterable
from functools import lru_cache
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__, codegen
from .bundle.models import ErrorCode, Field, Page
from .bundle.store import ContentStore, Snapshot, start_updates
from .catalog import (
    ALL_OPERATIONS,
    Catalog,
    LookupFailedError,
    contents,
    distinct_errors,
    operation_name,
)
from .logging_config import LOG_FILE, configure_logging, get_logger
from .prompts import register_prompts
from .tips import get_tip_section, list_tip_topics
from .validator import Issue, Level, RequestValidator, parse_body

log = get_logger("server")

Area = Literal["api", "sandbox", "bridge", "ai-kit"]
Method = Literal["GET", "POST", "PATCH", "PUT", "DELETE"]
Language = Literal["curl", "powershell", "python", "csharp"]
Stream = Literal["production", "sandbox", "upcoming"]

_SITE = "https://developer.adobe.com"
_MAX_PAGE_LENGTH = 40_000
_MAX_PASSAGE_LENGTH = 1_800
_MAX_SEARCH_RESULTS = 10
_MAX_RELATED = 5

mcp = MCPServer(
    "vipmp-docs",
    version=__version__,
    instructions=(
        "Adobe VIP Marketplace (VIPMP) Partner API documentation, from Adobe's own source.\n"
        "\n"
        "- A specific endpoint: `describe_vipmp_endpoint` gives its fields, a sample "
        "request, its errors and related release notes in one call.\n"
        "- Checking a request body: `validate_vipmp_request`.\n"
        "- Code to call an endpoint: `generate_vipmp_request`.\n"
        "- An error code: `list_vipmp_error_codes`.\n"
        "- Anything else: `search_vipmp_docs`, then `get_vipmp_page`.\n"
        "- What changed: `list_vipmp_releases`."
    ),
)
register_prompts(mcp)


@lru_cache(maxsize=1)
def _store() -> ContentStore:
    return ContentStore()


@lru_cache(maxsize=2)
def _catalog_for(snapshot: Snapshot) -> tuple[Catalog, RequestValidator]:
    catalog = Catalog(snapshot.bundle)
    return catalog, RequestValidator(catalog)


def _catalog() -> Catalog:
    return _catalog_for(_store().snapshot)[0]


def _tool[**P](title: str) -> Callable[[Callable[P, str]], Callable[P, str]]:
    """Register a read-only tool whose text result is sent once, not also as JSON."""
    return mcp.tool(
        title=title,
        annotations=ToolAnnotations(
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
        structured_output=False,
    )


@_tool("Search VIPMP docs")
def search_vipmp_docs(query: str, max_results: int = 5, area: Area | None = None) -> str:
    """
    Search the Adobe VIP Marketplace documentation. Returns the best pages with their most
    relevant sections.

    Args:
        query: Search terms, e.g. "create order", "oauth token", "3YC eligibility".
        max_results: Number of pages to return (1 to 10).
        area: Search only the API docs ("api"), the sandbox guide ("sandbox"), The Bridge
            ("bridge") or the AI Kit ("ai-kit"). Leave out to search everything.
    """
    limit = min(max(max_results, 1), _MAX_SEARCH_RESULTS)
    hits = _store().snapshot.search.search(query, limit, area)
    if not hits:
        return f"Nothing matches '{query}'. Try other words, or browse with `list_vipmp_docs`."
    out = [f"# Results for '{query}'"]
    for hit in hits:
        out.append(f"\n## {hit.page.title}\n`{hit.page.path}` ({hit.page.area})")
        remaining = _MAX_PASSAGE_LENGTH
        for passage in hit.passages[:3]:
            if remaining <= 0:
                break
            out.append(f"\n**{passage.heading}**\n\n{_shorten(passage.text, remaining)}")
            remaining -= len(passage.text)
    return "\n".join(out)


@_tool("List VIPMP docs pages")
def list_vipmp_docs(area: Area | None = None) -> str:
    """
    List every documentation page with its path, grouped by topic.

    Args:
        area: Only list one area: "api", "sandbox", "bridge" or "ai-kit".
    """
    pages = [page for page in _catalog().bundle.pages if area in (None, page.area)]
    out = [f"# VIPMP docs ({len(pages)} pages)"]
    group = ""
    for page in sorted(pages, key=lambda page: (page.area, page.path)):
        parts = page.path.removeprefix("/vipmp/").split("/")
        parts = [part for part in parts if part != "sandbox-portal"]
        topic = parts[1] if len(parts) > 1 else parts[0]
        heading = f"{page.area}: {topic.replace('-', ' ')}"
        if heading != group:
            group = heading
            out.append(f"\n## {heading}")
        out.append(f"- {page.title}: `{page.path}`")
    return "\n".join(out)


@_tool("Get VIPMP docs page")
def get_vipmp_page(path: str, section: str | None = None) -> str:
    """
    Read a documentation page. Very long pages return their outline and beginning; ask for
    a section to read the rest.

    Args:
        path: Page path, e.g. "/vipmp/docs/order-management/create-order". A
            developer.adobe.com link works too.
        section: Return only the section whose heading contains this text.
    """
    page = _find(_catalog().page, path)
    text = page.markdown if section is None else _section(page, section)
    header = f"_Source: {_SITE}{page.path}_\n\n"
    if len(text) <= _MAX_PAGE_LENGTH:
        return header + text
    outline = "\n".join(
        f"{'  ' * (level - 1)}- {heading}" for level, heading, _ in contents(page) if level < 4
    )
    return (
        f"{header}This page is long. Its sections are below, then the beginning. "
        f"Pass `section` to read the rest.\n\n{outline}\n\n---\n\n"
        f"{_shorten(text, _MAX_PAGE_LENGTH // 2)}"
    )


@_tool("Get VIPMP code examples")
def get_vipmp_code_examples(docs_path: str, language: str | None = None) -> str:
    """
    Return the code samples on a documentation page.

    Args:
        docs_path: Page path, as for `get_vipmp_page`.
        language: Only return one language, e.g. "json".
    """
    page = _find(_catalog().page, docs_path)
    samples = [
        (heading, name, code)
        for heading, name, code in _code_blocks(page)
        if language is None or name.lower() == language.lower()
    ]
    if not samples:
        return f"No code samples{f' in {language}' if language else ''} on `{page.path}`."
    out = [f"# Code samples from {page.title}\n`{page.path}`"]
    out.extend(f"\n## {heading}\n```{name}\n{code}\n```" for heading, name, code in samples)
    return "\n".join(out)


@_tool("List VIPMP API endpoints")
def list_vipmp_endpoints() -> str:
    """List every documented API endpoint with the page that describes it."""
    catalog = _catalog()
    out = [f"# VIPMP endpoints ({len(catalog.bundle.endpoints)})"]
    out.extend(
        f"- `{operation_name(endpoint)}`: {catalog.reference_page(endpoint).title} "
        f"(`{endpoint.pages[0]}`)"
        for endpoint in catalog.bundle.endpoints
    )
    return "\n".join(out)


@_tool("Describe VIPMP endpoint")
def describe_vipmp_endpoint(method: Method, path: str) -> str:
    """
    Everything the docs say about one endpoint: body fields, a sample request, error codes,
    related release notes and pages.

    Args:
        method: HTTP method.
        path: API path, e.g. "/v3/customers". Real IDs are fine in place of parameters.
    """
    catalog = _catalog()
    endpoint = _find(catalog.endpoint, f"{method} {path}")
    page = catalog.reference_page(endpoint)
    out = [f"# {operation_name(endpoint)}\n\n{page.title} (`{page.path}`)"]

    for table in catalog.query_tables(endpoint):
        out.append(f"\n## {' > '.join(table.section[1:])}\n\n{_field_table(table.fields)}")
    if fields := catalog.request_fields(endpoint):
        out.append(f"\n## Request fields\n\n{_field_table(fields)}")
    if samples := catalog.request_samples(endpoint):
        sample = codegen.format_json(samples[0])
        out.append(f"\n## Sample request\n\n```json\n{sample}\n```")

    errors = catalog.errors(endpoint)
    out.append(f"\n## Error codes ({len(errors)})\n")
    out.extend(_error_line(error) for error in errors)
    if not errors:
        out.append("None documented specifically for this endpoint.")

    mentions = [
        release
        for release in catalog.bundle.releases
        if endpoint.path.split("/{")[0] in release.body and _mentions(endpoint.path, release.body)
    ]
    if mentions:
        out.append("\n## Release notes\n")
        out.extend(
            f"- {release.date or 'Upcoming'} ({release.stream}): {release.title}"
            for release in mentions[:_MAX_RELATED]
        )
    if len(endpoint.pages) > 1:
        out.append("\n## Also mentioned on\n")
        out.extend(f"- `{other}`" for other in endpoint.pages[1 : _MAX_RELATED + 1])
    return "\n".join(out)


@_tool("Get VIPMP resource schema")
def get_vipmp_schema(resource_name: str | None = None) -> str:
    """
    Return the documented fields of a resource, such as Customer, Order or Address. These
    tables cover responses as well as requests.

    Args:
        resource_name: Part of a resource name. Leave out to list the resources.
    """
    resources = _catalog().resources()
    if resource_name is None:
        return "# VIPMP resources\n\n" + "\n".join(f"- {name}" for name in resources)
    wanted = resource_name.lower().replace(" ", "")
    exact = {name for name in resources if name.lower().replace(" ", "") == wanted}
    chosen = exact or {name for name in resources if wanted in name.lower().replace(" ", "")}
    if not chosen:
        raise ToolError(f"No resource matches '{resource_name}'. Known: {', '.join(resources)}.")
    return "\n\n".join(
        f"# {name}\n\n{_field_table(table.fields)}"
        for name, table in resources.items()
        if name in chosen
    )


@_tool("List VIPMP error codes")
def list_vipmp_error_codes(query: str | None = None) -> str:
    """
    Look up error codes (such as 1117) and the reason codes that refine them (such as
    INELIGIBLE_MARKET_SEGMENT), with their causes.

    Args:
        query: A code, an endpoint such as "POST /v3/customers", or words from the
            message. Leave out for a short list of every code.
    """
    catalog = _catalog()
    errors = catalog.bundle.error_codes
    if query:
        errors = _matching_errors(catalog, query)
    if not errors:
        return f"No documented error matches '{query}'."
    errors = distinct_errors(errors)
    out = [f"# VIPMP error codes ({len(errors)})", ""]
    if query:
        out.extend(_error_line(error, with_source=True) for error in errors)
    else:
        out.extend(f"- {_code(error)}: {_inline(error.message)[:120]}" for error in errors)
    return "\n".join(out)


@_tool("List VIPMP status codes")
def list_vipmp_status_codes(query: str | None = None) -> str:
    """
    List the status codes that describe the state of an account, order or subscription,
    such as 1000 (active) or 1002 (pending). For failed requests, use
    `list_vipmp_error_codes`.

    Args:
        query: Only codes whose number, description or resources contain this text.
    """
    codes = [
        code
        for code in _catalog().bundle.status_codes
        if _contains(query, code.code, code.description, code.resources)
    ]
    if not codes:
        return f"No status code matches '{query}'."
    return "\n".join(
        ["# VIPMP status codes", ""]
        + [f"- **{code.code}** ({code.resources}): {_inline(code.description)}" for code in codes]
    )


@_tool("List VIPMP release notes")
def list_vipmp_releases(
    since: str | None = None,
    section: Stream | None = None,
    query: str | None = None,
    limit: int = 10,
) -> str:
    """
    Return Adobe's release notes, newest first.

    Args:
        since: Only changes on or after this date (YYYY-MM-DD). Upcoming changes have no
            date, so they are left out unless you ask for that section.
        section: "production" for released changes, "sandbox" for sandbox changes, or
            "upcoming" for announced ones.
        query: Only changes that mention this text, e.g. "LGA".
        limit: Maximum number of changes.
    """
    releases = [
        release
        for release in _catalog().bundle.releases
        if section in (None, release.stream)
        and (not since or release.date >= since or release.stream == section == "upcoming")
        and _contains(query, release.title, release.body)
    ]
    if not releases:
        return "No release notes match."
    shown = releases[: max(limit, 1)]
    out = [f"# VIPMP release notes ({len(shown)} of {len(releases)})"]
    out.extend(
        f"\n## {release.title}\n_{release.date or 'No date'}, {release.stream} "
        f"(`{release.page}`)_\n\n{release.body}"
        for release in shown
    )
    return "\n".join(out)


@_tool("Validate VIPMP request body")
def validate_vipmp_request(endpoint: str, body_json: str) -> str:
    """
    Check a JSON request body against Adobe's documentation, including nested objects:
    unknown or missing fields, types, lengths and formats.

    Args:
        endpoint: "METHOD /path", e.g. "POST /v3/customers".
        body_json: The request body as JSON text.
    """
    catalog, validator = _catalog_for(_store().snapshot)
    found = _find(catalog.endpoint, endpoint)
    try:
        body = parse_body(body_json)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    name = operation_name(found)
    if not validator.is_documented(found):
        raise ToolError(
            f"Adobe publishes no sample or field list for the body of `{name}`, so it can't "
            f"be checked. See `{found.pages[0]}`."
        )
    issues = validator.validate(found, body)
    counts = {level: sum(issue.level == level for issue in issues) for level in Level}
    if not issues:
        verdict = "No problems found"
    elif counts[Level.ERROR]:
        verdict = f"{counts[Level.ERROR]} error(s), {counts[Level.WARNING]} warning(s)"
    else:
        verdict = f"No definite errors, {counts[Level.WARNING]} thing(s) to check"
    return "\n".join(
        [
            f"# {verdict}: {name}",
            "",
            *(_issue_line(issue) for issue in issues),
            "",
            "_Checked against Adobe's samples and field tables. Adobe publishes no formal "
            "schema, so a clean result doesn't guarantee the request will be accepted._",
        ]
    )


@_tool("Generate VIPMP request code")
def generate_vipmp_request(
    endpoint: str,
    body_json: str | None = None,
    language: Language = "curl",
) -> str:
    """
    Write code that calls an endpoint. It reads credentials and IDs from environment
    variables, so it runs once those are set.

    Args:
        endpoint: "METHOD /path", e.g. "POST /v3/customers". Real IDs are kept.
        body_json: The request body as JSON text. Leave out to use Adobe's sample.
        language: "curl", "powershell", "python" (httpx) or "csharp" (HttpClient).
    """
    catalog = _catalog()
    found = _find(catalog.endpoint, endpoint)
    path = endpoint.split()[1].replace("<", "{").replace(">", "}")
    notes = []
    try:
        body = parse_body(body_json) if body_json else None
        if body is None and found.method != "GET":
            body = next(iter(catalog.request_samples(found)), None)
            notes.append(
                "The body is Adobe's sample. Replace its values with your own."
                if body
                else f"Adobe publishes no sample body for this. See `{found.pages[0]}`."
            )
        code = codegen.generate(language, found.method, path, body)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    variables = ", ".join(f"`{name}`" for name in codegen.environment_variables(path))
    notes.append(f"Set these environment variables first: {variables}.")
    notes.append("The sandbox base URL is `https://partnersandbox-stage.adobe.io`.")
    fence = {"curl": "bash"}.get(language, language)
    return f"```{fence}\n{code}\n```\n\n" + "\n".join(f"- {note}" for note in notes)


@_tool("Get VIPMP tips for a topic")
def get_vipmp_tips(topic: str) -> str:
    """
    Return SoftwareOne's own tips on a topic: commercial rules and gotchas that Adobe's
    docs don't cover.

    Args:
        topic: One of the topics from `list_vipmp_tip_topics`. Case and punctuation don't
            matter.
    """
    body = get_tip_section(topic)
    if body:
        return f"# SoftwareOne tips: {topic}\n\n{body}"
    topics = ", ".join(list_tip_topics()) or "none yet"
    return f"There are no SoftwareOne tips on '{topic}'. Topics with tips: {topics}."


@_tool("List VIPMP tip topics")
def list_vipmp_tip_topics() -> str:
    """List the topics that have SoftwareOne tips, for `get_vipmp_tips`."""
    topics = list_tip_topics()
    return "\n".join(f"- {topic}" for topic in topics) or "There are no tips yet."


@_tool("VIPMP server info")
def vipmp_server_info() -> str:
    """Report the server version and how current its documentation is."""
    snapshot = _store().snapshot
    bundle = snapshot.bundle
    origin = {"update": "downloaded update", "package": "copy shipped with the package"}
    return "\n".join(
        [
            f"- **Version:** {__version__} (Python {platform.python_version()})",
            f"- **Content:** {origin[snapshot.origin]}, built {bundle.built_at}",
            f"- **Adobe commit:** {bundle.source_commit} ({bundle.source_committed_at})",
            f"- **Pages:** {len(bundle.pages)}",
            f"- **Endpoints:** {len(bundle.endpoints)}",
            f"- **Error codes:** {len({error.code for error in bundle.error_codes})}",
            f"- **Log file:** `{LOG_FILE}`",
        ]
    )


def _find[T](lookup: Callable[[str], T], text: str) -> T:
    """Look something up, reporting a miss to the client as a failed call."""
    try:
        return lookup(text)
    except LookupFailedError as exc:
        raise ToolError(str(exc)) from exc


def _section(page: Page, wanted: str) -> str:
    headings = list(contents(page))
    lines = page.markdown.splitlines()
    for index, (level, heading, start) in enumerate(headings):
        if wanted.lower() in heading.lower():
            following = (line for depth, _, line in headings[index + 1 :] if depth <= level)
            return "\n".join(lines[start : next(following, len(lines))])
    names = "\n".join(f"- {heading}" for _, heading, _ in headings)
    raise ToolError(f"`{page.path}` has no section matching '{wanted}'. Its sections:\n{names}")


def _code_blocks(page: Page) -> Iterable[tuple[str, str, str]]:
    headings = {line: heading for _, heading, line in contents(page)}
    heading = page.title
    language = ""
    block: list[str] | None = None
    for number, line in enumerate(page.markdown.splitlines()):
        heading = headings.get(number, heading)
        if line.lstrip().startswith("```"):
            if block is None:
                language, block = line.strip().strip("`").strip(), []
            else:
                yield heading, language, "\n".join(block)
                block = None
        elif block is not None:
            block.append(line)


def _matching_errors(catalog: Catalog, query: str) -> list[ErrorCode]:
    wanted = query.strip()
    if " /" in wanted:
        return catalog.errors(_find(catalog.endpoint, wanted))
    exact = [
        error
        for error in catalog.bundle.error_codes
        if wanted.upper() in {error.code, error.parent_code}
    ]
    return exact or [
        error
        for error in catalog.bundle.error_codes
        if _contains(wanted, error.code, error.message, error.operations, error.resolution)
        or any(_contains(wanted, operation) for operation in error.endpoints)
        or _contains(wanted, error.page.replace("-", " "))
    ]


def _code(error: ErrorCode) -> str:
    return f"{error.parent_code} {error.code}".strip()


def _error_line(error: ErrorCode, *, with_source: bool = False) -> str:
    status = f" (HTTP {error.http_status})" if error.http_status else ""
    parts = [f"- **{_code(error)}**{status}: {_inline(error.message)}"]
    if error.resolution:
        parts.append(f"  {_inline(error.resolution)}")
    if with_source:
        operations = ["any endpoint" if op == ALL_OPERATIONS else op for op in error.endpoints]
        scope = f"{', '.join(operations)}; " if operations else ""
        parts.append(f"  _{scope}`{error.page}`_")
    return "\n".join(parts)


def _issue_line(issue: Issue) -> str:
    return f"- **{issue.level.value.capitalize()}** `{issue.path}`: {issue.message}"


def _field_table(fields: list[Field]) -> str:
    required = {True: "yes", False: "no", None: ""}
    rows = [
        [
            f"`{field.name}`" + (" (read-only)" if field.read_only else ""),
            field.type,
            required[field.required],
            field.description,
            field.constraints,
        ]
        for field in fields
    ]
    header = ["Field", "Type", "Required", "Description", "Limits"]
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(
        "| " + " | ".join(_inline(cell).replace("|", "\\|") for cell in line) + " |"
        for line in lines
    )


def _mentions(path: str, text: str) -> bool:
    """Report whether text names this exact path, not a longer one."""
    pieces = [piece.split("}")[-1] for piece in path.split("{")]
    position = 0
    for piece in pieces:
        position = text.find(piece, position)
        if position < 0:
            return False
        position += len(piece)
    return text[position : position + 1] not in {"/", "-"} if pieces[-1] else True


def _contains(query: str | None, *texts: str) -> bool:
    return query is None or any(query.lower() in text.lower() for text in texts)


def _inline(text: str) -> str:
    return " ".join(text.split())


def _shorten(text: str, limit: int) -> str:
    """Cut text at a line end, saying so."""
    if len(text) <= limit:
        return text
    kept = text[:limit].rpartition("\n")[0] or text[:limit]
    closing = "\n```" if kept.count("```") % 2 else ""
    return f"{kept}{closing}\n\n_(cut short; use `get_vipmp_page` for the rest)_"


def main() -> None:
    """Run the server over stdio."""
    configure_logging()
    log.info("starting vipmp-docs %s", __version__)
    start_updates(_store())
    mcp.run()


if __name__ == "__main__":
    main()
