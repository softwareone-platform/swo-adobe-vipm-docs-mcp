from __future__ import annotations

import posixpath
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

_FENCE = re.compile(r"^\s*(```|~~~)")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
_CELL_BREAK = re.compile(r"(?<!\\)\|")
_LINE_BREAK = re.compile(r"\s*\\?<br\s*/?\s*\\?>\s*", re.IGNORECASE)
_LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)([^)]*)\)")
_COMPONENT = re.compile(r"^<[A-Z]\w*\s+slots=.*/>\s*$")
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_ESCAPED = re.compile(r"\\([<>_|*\[\]{}#])")


@dataclass
class Table:
    """A Markdown table with inline formatting removed from every cell."""

    headers: list[str]
    rows: list[list[str]]
    line: int

    def column(self, *names: str) -> int | None:
        """Return the index of the first header matching any of ``names``, in name order."""
        return next((self.headers.index(name) for name in names if name in self.headers), None)


@dataclass
class Section:
    """The content between one heading and the next, of any level."""

    headings: list[str]
    level: int
    lines: list[str] = field(default_factory=list)
    prose: list[str] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)

    @property
    def heading(self) -> str:
        """The section's own heading, or an empty string for a page preamble."""
        return self.headings[-1] if self.headings else ""

    @property
    def body(self) -> str:
        """The section's Markdown without its heading."""
        return "\n".join(self.lines).strip()


def plain_text(markdown: str) -> str:
    """Strip inline Markdown from a fragment, turning HTML breaks into newlines."""
    text = _LINE_BREAK.sub("\n", markdown)
    text = _LINK.sub(lambda match: match.group(2), text)
    text = re.sub(r"`([^`]*)`", r"\1", text).replace("**", "").replace("&nbsp;", " ")
    text = _ESCAPED.sub(r"\1", text)
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def render_page(source: str, page_path: str, *, is_index: bool) -> str:
    """Turn an Adobe source file into Markdown that reads well on its own.

    Args:
        source: Raw file content.
        page_path: Site path of the page, such as ``/vipmp/docs/lga/create``.
        is_index: Whether the file is an ``index.md``, which changes how links resolve.

    Returns:
        Markdown without front matter or site components, and with absolute doc links.
    """
    base = page_path if is_index else posixpath.dirname(page_path)
    rendered = []
    for line, fenced in _walk(_FRONT_MATTER.sub("", source)):
        if fenced:
            rendered.append(line)
        elif not _COMPONENT.match(line):
            line = _LINE_BREAK.sub("<br>", line).replace("\\<", "<").replace("\\>", ">")
            rendered.append(_LINK.sub(lambda match: _absolute_link(match, base), line))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(rendered)).strip()


def front_matter_title(source: str) -> str:
    """Return the front matter ``title``, or an empty string."""
    block = _FRONT_MATTER.match(source)
    title = re.search(r"^title:\s*(.+)$", block.group(1), re.MULTILINE) if block else None
    return title.group(1).strip(" \"'") if title else ""


def parse_sections(markdown: str) -> list[Section]:
    """Split a rendered page into sections and parse the tables in each."""
    sections = [Section(headings=[], level=0)]
    trail: list[tuple[int, str]] = []
    walked = list(_walk(markdown))
    index = 0
    while index < len(walked):
        line, fenced = walked[index]
        heading = None if fenced else _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            trail = [entry for entry in trail if entry[0] < level]
            trail.append((level, plain_text(heading.group(2))))
            sections.append(Section(headings=[text for _, text in trail], level=level))
            index += 1
            continue
        section = sections[-1]
        section.lines.append(line)
        if not fenced:
            section.prose.append(line)
            if _starts_table(walked, index):
                end = _table_end(walked, index)
                block = [text for text, _ in walked[index:end]]
                section.tables.append(_parse_table(block, index + 1))
                section.lines.extend(block[1:])
                section.prose.extend(block[1:])
                index = end
                continue
        index += 1
    return sections


def _walk(text: str) -> Iterator[tuple[str, bool]]:
    """Yield each line with whether it belongs to a fenced code block."""
    marker = ""
    for line in text.splitlines():
        fence = _FENCE.match(line)
        if fence and not marker:
            marker = fence.group(1)
            yield line, True
        elif fence and fence.group(1) == marker:
            marker = ""
            yield line, True
        else:
            yield line, bool(marker)


def _starts_table(walked: list[tuple[str, bool]], index: int) -> bool:
    if index + 1 >= len(walked) or "|" not in walked[index][0]:
        return False
    rule, fenced = walked[index + 1]
    return not fenced and "|" in rule and bool(_TABLE_RULE.match(rule))


def _table_end(walked: list[tuple[str, bool]], start: int) -> int:
    end = start + 2
    while end < len(walked) and not walked[end][1] and "|" in walked[end][0]:
        end += 1
    return end


def _parse_table(block: list[str], line: int) -> Table:
    headers = [" ".join(cell.lower().split()) for cell in _split_row(block[0])]
    width = len(headers)
    rows = [_split_row(row) for row in block[2:]]
    return Table(headers, [(row + [""] * width)[:width] for row in rows], line)


def _split_row(line: str) -> list[str]:
    trimmed = re.sub(r"(?<!\\)\|\s*$", "", line.strip().removeprefix("|"))
    return [plain_text(cell) for cell in _CELL_BREAK.split(trimmed)]


def _absolute_link(match: re.Match[str], base: str) -> str:
    bang, label, target, rest = match.groups()
    address, separator, anchor = target.partition("#")
    if not address.endswith(".md") or "://" in address:
        return match.group(0)
    root = "/vipmp" if address.startswith("/") else base
    resolved = posixpath.normpath(posixpath.join(root, address.lstrip("/")))
    resolved = resolved.removesuffix(".md").removesuffix("/index")
    return f"{bang}[{label}]({resolved}{separator}{anchor}{rest})"
