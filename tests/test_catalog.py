import pytest

from tests.content import shipped_store
from vipmp_docs_mcp.catalog import Catalog, LookupFailedError


@pytest.fixture(scope="module")
def catalog():
    return Catalog(shipped_store().snapshot.bundle)


@pytest.mark.parametrize(
    "path",
    [
        "/vipmp/docs/lga/create",
        "/vipmp/docs/lga/create/",
        "docs/lga/create",
        "lga/create.md",
        "https://developer.adobe.com/vipmp/docs/lga/create/#request",
    ],
)
def test_finds_a_page_however_it_is_written(catalog, path):
    result = catalog.page(path)

    assert result.path == "/vipmp/docs/lga/create"


def test_suggests_similar_pages(catalog):
    with pytest.raises(LookupFailedError, match="order-management/create-order"):
        catalog.page("/vipmp/docs/create-order")


@pytest.mark.parametrize(
    "operation",
    [
        "GET /v3/customers/{customer-id}",
        "get v3/customers/1005944528",
        "GET /v3/customers/<customer-id>/?x=1",
        "GET https://partners.adobe.io/v3/customers/1005944528",
    ],
)
def test_finds_an_endpoint_however_it_is_written(catalog, operation):
    result = catalog.endpoint(operation)

    assert result.path == "/v3/customers/{customer-id}"


@pytest.mark.parametrize("operation", ["POST /", "POST /v3/nothing/here", "/v3/customers", ""])
def test_never_guesses_an_endpoint(catalog, operation):
    with pytest.raises(LookupFailedError):
        catalog.endpoint(operation)


def test_errors_belong_to_the_endpoint(catalog):
    result = catalog.errors(catalog.endpoint("POST /v3/resellers"))

    assert {"1114", "4115"} <= {error.code for error in result}
    assert "2141" not in {error.code for error in result}


def test_first_sample_can_be_sent_as_it_is(catalog):
    result = catalog.request_samples(catalog.endpoint("POST /v3/customers/1/orders"))[0]

    assert "|" not in result["orderType"]
