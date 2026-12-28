import pytest
from vipmp_content_builder.markdown import parse_sections
from vipmp_content_builder.releases import parse_date, parse_releases

PAGE = "/vipmp/docs/release-notes"


def parse(markdown, page=PAGE):
    return [
        (release.date, release.stream, release.title, release.body)
        for release in parse_releases(page, parse_sections(markdown))
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("April 09, 2026", "2026-04-09"),
        ("June 10th , 2024", "2024-06-10"),
        ("Earlier releases", ""),
        ("Smarch 13, 2026", ""),
    ],
)
def test_parse_date(text, expected):
    result = parse_date(text)

    assert result == expected


def test_reads_title_above_date():
    result = parse("# R\n\n## Data exports\n\n### November 23, 2026\n\nBody\n\n### More\n\nDetail")

    assert result == [
        ("2026-11-23", "production", "Data exports", "Body\n\n### More\n\nDetail"),
    ]


def test_reads_date_above_title_in_both_streams():
    markdown = """
# R
## API changes
### June 23, 2026
#### One
First
##### Detail
Extra
#### Two
Second
## Sandbox changes
### June 24, 2026
Direct
"""

    result = parse(markdown)

    assert result == [
        ("2026-06-23", "production", "One", "First\n\n##### Detail\n\nExtra"),
        ("2026-06-23", "production", "Two", "Second"),
        ("2026-06-24", "sandbox", "June 24, 2026", "Direct"),
    ]


def test_reads_upcoming_releases_without_dates():
    result = parse("# U\n\n## Feature\n\nSoon\n\n### Part\n\nMore", f"{PAGE}/upcoming-releases")

    assert result == [("", "upcoming", "Feature", "Soon\n\n### Part\n\nMore")]


def test_reads_yearly_table():
    markdown = (
        "| Documentation version | Release notes |\n|---|---|\n| August 20, 2024 | Worldwide |"
    )

    result = parse(markdown)

    assert result == [("2024-08-20", "production", "August 20, 2024", "Worldwide")]
