import pytest

from vipmp_docs_mcp.bundle.models import COLLECTION_NAMES, BundleFormatError, ContentBundle


@pytest.fixture
def raw():
    return {
        "format_version": 1,
        "built_at": "2026-01-01T00:00:00+00:00",
        "source_commit": "abc",
        "source_committed_at": "2026-01-01T00:00:00+00:00",
        **{name: [] for name in COLLECTION_NAMES},
    }


def test_ignores_fields_added_by_newer_builders(raw):
    raw["future"] = {"anything": 1}
    raw["endpoints"] = [{"method": "GET", "path": "/v3/x", "pages": [], "future": True}]

    result = ContentBundle.from_mapping(raw)

    assert result.endpoints[0].path == "/v3/x"


@pytest.mark.parametrize(
    "change",
    [
        {"format_version": 2},
        {"pages": [{"path": "/x"}]},
        {"endpoints": None},
        {"field_tables": ["text"]},
    ],
)
def test_rejects_bundles_it_cannot_read(raw, change):
    with pytest.raises(BundleFormatError):
        ContentBundle.from_mapping({**raw, **change})


def test_rejects_non_objects():
    with pytest.raises(BundleFormatError):
        ContentBundle.from_mapping([])
