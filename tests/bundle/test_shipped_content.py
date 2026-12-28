import pytest

from vipmp_docs_mcp.bundle.store import ContentStore


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    return ContentStore(cached=tmp_path_factory.mktemp("cache") / "none.json").snapshot


@pytest.mark.parametrize(
    ("query", "page"),
    [
        ("create order", "docs/order-management/create-order"),
        ("create customer", "docs/customer-account/create-customer-account"),
        ("how do I create a reseller account", "docs/reseller-account/create-reseller-account"),
        ("error codes", "docs/references/error-handling"),
        ("status code 1022", "docs/references/error-handling"),
        ("3YC eligibility", "docs/customer-account/three-year-commit"),
        ("oauth token", "docs/authentication/oauth-credentials"),
        ("rate limits", "docs/references/rate-limits"),
        ("price list", "docs/manage-pricing"),
        ("LGA convert", "docs/lga/convert"),
        ("companyName regex", "docs/references/validations"),
        ("supported countries", "docs/references/supported-locales"),
        ("upcoming releases", "docs/release-notes/upcoming-releases"),
        ("create order in sandbox", "sandbox/sandbox-portal/order-management/create-order"),
    ],
)
def test_search_finds_the_obvious_page_first(snapshot, query, page):
    result = snapshot.search.search(query, limit=1)

    assert result[0].page.path == f"/vipmp/{page}"


def test_search_can_be_limited_to_an_area(snapshot):
    result = snapshot.search.search("create order", limit=10, area="sandbox")

    assert {hit.page.area for hit in result} == {"sandbox"}


@pytest.mark.parametrize("query", ["", "the", "xyzzyplugh"])
def test_search_without_matches_is_empty(snapshot, query):
    result = snapshot.search.search(query)

    assert result == []


@pytest.mark.parametrize("code", ["1114", "1117", "2141", "4118", "5117"])
def test_documented_error_codes_are_present(snapshot, code):
    result = {error.code for error in snapshot.bundle.error_codes}

    assert code in result


@pytest.mark.parametrize(
    ("method", "path", "page"),
    [
        ("POST", "/v3/customers", "customer-account/create-customer-account"),
        ("GET", "/v3/customers/{customer-id}", "customer-account/get-customer-account"),
        ("PATCH", "/v3/customers/{customer-id}", "customer-account/update-customer-account"),
        ("POST", "/v3/resellers", "reseller-account/create-reseller-account"),
        ("POST", "/v3/customers/{customer-id}/orders", "order-management/create-order"),
    ],
)
def test_endpoints_lead_with_their_reference_page(snapshot, method, path, page):
    endpoints = {(entry.method, entry.path): entry for entry in snapshot.bundle.endpoints}

    result = endpoints[method, path].pages[0]

    assert result == f"/vipmp/docs/{page}"


def test_page_text_includes_tables(snapshot):
    pages = {page.path: page.markdown for page in snapshot.bundle.pages}

    result = pages["/vipmp/docs/references/error-handling"]

    assert "Invalid Distributor" in result
