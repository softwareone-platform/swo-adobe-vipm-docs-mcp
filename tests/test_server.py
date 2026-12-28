import pytest
from mcp.client import Client

from tests.content import shipped_store
from vipmp_docs_mcp import __version__, server


@pytest.fixture(autouse=True)
def _shipped_content(monkeypatch):
    store = shipped_store()
    monkeypatch.setattr(server, "_store", lambda: store)


@pytest.fixture
def call():
    async def run(name, **arguments):
        async with Client(server.mcp) as client:
            result = await client.call_tool(name, arguments)
        return result.is_error, result.content[0].text, result.structured_content

    return run


async def test_every_tool_is_read_only_and_described():
    async with Client(server.mcp) as client:
        tools = (await client.list_tools()).tools

    result = [tool.name for tool in tools if not tool.annotations.read_only_hint]

    assert (result, all(tool.description for tool in tools)) == ([], True)
    assert server.mcp.version == __version__


@pytest.mark.parametrize(
    ("name", "arguments", "expected"),
    [
        ("search_vipmp_docs", {"query": "create order"}, "order-management/create-order"),
        ("search_vipmp_docs", {"query": "order", "area": "bridge"}, "(bridge)"),
        ("search_vipmp_docs", {"query": "xyzzy"}, "Nothing matches"),
        ("list_vipmp_docs", {"area": "sandbox"}, "/vipmp/sandbox"),
        ("get_vipmp_page", {"path": "references/error-handling"}, "Invalid Distributor"),
        ("get_vipmp_page", {"path": "flex-discounts/apis"}, "This page is long"),
        (
            "get_vipmp_page",
            {"path": "references/error-handling", "section": "2129"},
            "INELIGIBLE_MARKET_SEGMENT",
        ),
        ("get_vipmp_code_examples", {"docs_path": "lga/create", "language": "json"}, "```json"),
        ("get_vipmp_code_examples", {"docs_path": "docs/support"}, "No code samples"),
        ("list_vipmp_endpoints", {}, "POST /v3/resellers"),
        (
            "describe_vipmp_endpoint",
            {"method": "POST", "path": "/v3/customers/123/orders"},
            "extLineItemNumber",
        ),
        (
            "describe_vipmp_endpoint",
            {"method": "GET", "path": "/v3/reports"},
            "`offset`",
        ),
        ("get_vipmp_schema", {}, "- Address"),
        ("get_vipmp_schema", {"resource_name": "address"}, "`postalCode`"),
        ("list_vipmp_error_codes", {}, "- 1114: Invalid Distributor"),
        ("list_vipmp_error_codes", {"query": "1114"}, "POST /v3/resellers"),
        ("list_vipmp_error_codes", {"query": "2129"}, "INELIGIBLE_MARKET_SEGMENT"),
        ("list_vipmp_error_codes", {"query": "POST /v3/resellers"}, "1114"),
        ("list_vipmp_error_codes", {"query": "xyzzy"}, "No documented error"),
        ("list_vipmp_status_codes", {"query": "pending"}, "1002"),
        ("list_vipmp_releases", {"since": "2026-11-27"}, "Local currency support"),
        ("list_vipmp_releases", {"section": "upcoming", "since": "2026-01-01"}, "upcoming"),
        ("list_vipmp_releases", {"since": "2099-01-01"}, "No release notes"),
        (
            "validate_vipmp_request",
            {"endpoint": "POST /v3/customers", "body_json": "{}"},
            "2 thing(s) to check",
        ),
        ("generate_vipmp_request", {"endpoint": "GET /v3/customers/<customer-id>"}, "CUSTOMER_ID"),
        (
            "generate_vipmp_request",
            {"endpoint": "POST /v3/customers", "language": "python"},
            "'resellerId'",
        ),
        ("get_vipmp_tips", {"topic": "customer_lifecycle"}, "globalSalesEnabled"),
        ("get_vipmp_tips", {"topic": "3YC"}, "Topics with tips: Customer lifecycle"),
        ("list_vipmp_tip_topics", {}, "- Customer lifecycle"),
        ("vipmp_server_info", {}, "Adobe commit"),
    ],
)
async def test_tools_answer(call, name, arguments, expected):
    is_error, text, structured = await call(name, **arguments)

    result = (is_error, structured)

    assert result == (False, None)
    assert expected in text


@pytest.mark.parametrize(
    ("name", "arguments", "expected"),
    [
        ("get_vipmp_page", {"path": "/nope"}, "No page at"),
        ("get_vipmp_page", {"path": "docs/support", "section": "nope"}, "no section"),
        ("describe_vipmp_endpoint", {"method": "PATCH", "path": "/v3/customers"}, "Similar"),
        ("get_vipmp_schema", {"resource_name": "nope"}, "Known: Reseller"),
        ("validate_vipmp_request", {"endpoint": "POST /v3/customers", "body_json": "{"}, "JSON"),
        (
            "validate_vipmp_request",
            {"endpoint": "PATCH /v3/customers/1/reseller-changes", "body_json": "{}"},
            "can't be checked",
        ),
        ("generate_vipmp_request", {"endpoint": "GET /v3/customers/$(id)"}, "not valid"),
    ],
)
async def test_failures_are_reported_as_errors(call, name, arguments, expected):
    is_error, text, _ = await call(name, **arguments)

    result = (is_error, expected in text)

    assert result == (True, True)
