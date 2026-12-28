import pytest
from vipmp_content_builder.endpoints import EndpointCollector, canonical_path
from vipmp_content_builder.markdown import parse_sections


def collect(**pages):
    collector = EndpointCollector()
    for name, markdown in pages.items():
        collector.add_page(f"/vipmp/docs/{name.replace('_', '-')}", parse_sections(markdown))
    return collector.endpoints()


@pytest.mark.parametrize(
    "written",
    [
        "/v3/customers/<customer-id>/orders",
        "v3/customers/{customerId}/orders",
        "/v3/customers/{{customerId}}/orders/",
        "/v3/customers/1005944528/orders",
    ],
)
def test_canonical_path_unifies_parameters(written):
    result = canonical_path(written)

    assert result == "/v3/customers/{customer-id}/orders"


@pytest.mark.parametrize(
    "markdown",
    [
        "# T\n\n| Endpoint | Method|\n|---|---|\n|/v3/reports| POST|",
        "# T\n\n| Endpoint | Description |\n|---|---|\n| `/v3/reports` | POST |",
        "# T\n\n| Path | Request Method |\n|---|---|\n| `<ENV ROOT URL>/v3/reports` | POST |",
        "# T\n\nUse the `POST /v3/reports` endpoint.",
        "# T\n\nUse `POST <ENV ROOT URL>/v3/reports`.",
    ],
)
def test_finds_endpoints_in_every_documented_form(markdown):
    result = collect(page=markdown)

    assert [(endpoint.method, endpoint.path) for endpoint in result] == [("POST", "/v3/reports")]


def test_corrects_shorthand_order_path():
    result = collect(page="Send `POST /v3/orders`.")

    assert result[0].path == "/v3/customers/{customer-id}/orders"


def test_ranks_the_reference_page_first():
    table = "# T\n\n| Endpoint | Method|\n|---|---|\n|/v3/reports| POST|"

    result = collect(auto_reports=table, create_report=table, faq="`POST /v3/reports`")

    assert result[0].pages == [
        "/vipmp/docs/create-report",
        "/vipmp/docs/auto-reports",
        "/vipmp/docs/faq",
    ]


def test_ignores_endpoints_in_code_samples():
    result = collect(page="# T\n\n```\nGET /v3/internal\n```")

    assert result == []
