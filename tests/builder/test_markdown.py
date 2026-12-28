import pytest
from vipmp_content_builder.markdown import parse_sections, plain_text, render_page


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        (r"String \<br /\>Optional", "String\nOptional"),
        ("**Order Status:** `1000`", "Order Status: 1000"),
        ("See [Update](./update.md#x) now", "See Update now"),
        (r"\<customer-id\>", "<customer-id>"),
    ],
)
def test_plain_text_strips_formatting(markdown, expected):
    result = plain_text(markdown)

    assert result == expected


@pytest.mark.parametrize(
    ("is_index", "link", "expected"),
    [
        (False, "convert.md#steps", "/vipmp/docs/lga/convert#steps"),
        (False, "../references/index.md", "/vipmp/docs/references"),
        (True, "convert.md", "/vipmp/docs/lga/convert"),
        (True, "/docs/support.md", "/vipmp/docs/support"),
        (True, "https://example.com/a.md", "https://example.com/a.md"),
    ],
)
def test_render_page_makes_doc_links_absolute(is_index, link, expected):
    path = "/vipmp/docs/lga" if is_index else "/vipmp/docs/lga/create"

    result = render_page(f"[here]({link})", path, is_index=is_index)

    assert result == f"[here]({expected})"


def test_render_page_drops_site_markup_but_keeps_code():
    source = '---\ntitle: T\n---\n<Embed slots="video" />\n\n```json\n{"a": "\\<b\\>"}\n```'

    result = render_page(source, "/vipmp/docs/x", is_index=False)

    assert result == '```json\n{"a": "\\<b\\>"}\n```'


def test_parse_sections_tracks_nested_headings():
    markdown = "# A\n\n## B\n\n### C\n\ntext\n\n## D"

    result = parse_sections(markdown)

    assert [section.headings for section in result[1:]] == [
        ["A"],
        ["A", "B"],
        ["A", "B", "C"],
        ["A", "D"],
    ]


def test_parse_sections_reads_tables_with_uneven_rows():
    markdown = "| A | B |\n|---|---|\n| 1 |\n| x \\| y | 2 | 3 |\n\nafter"

    result = parse_sections(markdown)[0].tables[0]

    assert (result.headers, result.rows) == (["a", "b"], [["1", ""], ["x | y", "2"]])


def test_parse_sections_ignores_headings_and_tables_in_code():
    markdown = "# A\n\n```\n# not a heading\n| x | y |\n|---|---|\n```"

    result = parse_sections(markdown)

    assert [(section.heading, section.tables) for section in result] == [("", []), ("A", [])]
