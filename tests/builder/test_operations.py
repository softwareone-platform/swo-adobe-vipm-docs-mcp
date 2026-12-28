import pytest
from vipmp_content_builder.operations import resolve_operations

ORDERS = "/v3/customers/{customer-id}/orders"


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        ("Create Order, Preview Order", [f"POST {ORDERS}"]),
        ("Get Order History (V3)", [f"GET {ORDERS}"]),
        ("Get Order Details", [f"GET {ORDERS}/{{order-id}}"]),
        ("Preview Revert Switch", [f"POST {ORDERS}"]),
        (
            "Create Reseller\nUpdate Reseller",
            ["POST /v3/resellers", "PATCH /v3/resellers/{reseller-id}"],
        ),
        ("All (except for GETs)", ["*"]),
        ("Get All Subscriptions", ["GET /v3/customers/{customer-id}/subscriptions"]),
        ("Deprecated", []),
        ("", []),
    ],
)
def test_resolves_adobes_operation_names(names, expected):
    result = resolve_operations(names)

    assert result == expected
