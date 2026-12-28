from __future__ import annotations

import re

ALL_OPERATIONS = "*"

_CUSTOMER = "/v3/customers/{customer-id}"
_ORDERS = f"{_CUSTOMER}/orders"
_SUBSCRIPTIONS = f"{_CUSTOMER}/subscriptions"
_DEPLOYMENTS = f"{_CUSTOMER}/deployments"

# Adobe's error tables name operations loosely ("Create Return Order (V3)"), so these
# match on wording. The first match wins, so specific names come before general ones.
_OPERATIONS = tuple(
    (re.compile(pattern), operation)
    for pattern, operation in (
        (r"^all\b(?! subscr)", ALL_OPERATIONS),
        (r"flexible discount", "GET /v3/flex-discounts"),
        (r"price list", "POST /v3/pricelist"),
        (r"recommendation", "POST /v3/recommendations"),
        (r"create report", "POST /v3/reports"),
        (r"list reports", "GET /v3/reports"),
        (r"get report", "GET /v3/reports/{report-id}"),
        (r"preview offers", "GET /v3/memberships/{membership-id}/offers"),
        (r"transfer subscriptions", "POST /v3/memberships/{membership-id}/transfers"),
        (r"get transfer", "GET /v3/memberships/{membership-id}/transfers/{transfer-id}"),
        (r"reseller change", "POST /v3/transfers"),
        (r"create deployment", f"POST {_DEPLOYMENTS}"),
        (r"update deployment", f"PATCH {_DEPLOYMENTS}/{{deployment-id}}"),
        (r"get all subscriptions", f"GET {_SUBSCRIPTIONS}"),
        (r"get subscription", f"GET {_SUBSCRIPTIONS}/{{subscription-id}}"),
        (r"create subscription", f"POST {_SUBSCRIPTIONS}"),
        (r"update subscription", f"PATCH {_SUBSCRIPTIONS}/{{subscription-id}}"),
        (r"create reseller", "POST /v3/resellers"),
        (r"get reseller", "GET /v3/resellers/{reseller-id}"),
        (r"update reseller", "PATCH /v3/resellers/{reseller-id}"),
        (r"create customer", "POST /v3/customers"),
        (r"get customer", f"GET {_CUSTOMER}"),
        (r"update customer", f"PATCH {_CUSTOMER}"),
        (r"get order history", f"GET {_ORDERS}"),
        (r"get order", f"GET {_ORDERS}/{{order-id}}"),
        (r"\border\b|preview (?:renewal|revert|switch)", f"POST {_ORDERS}"),
    )
)


def resolve_operations(names: str) -> list[str]:
    """Translate the operations listed in an error table into endpoints.

    Args:
        names: The table cell, such as ``Create Order, Preview Order``.

    Returns:
        ``METHOD /path`` strings without duplicates, or ``*`` for every operation.
        Names that match nothing are left out.
    """
    resolved = [
        next((operation for pattern, operation in _OPERATIONS if pattern.search(name)), None)
        for name in map(str.strip, re.split(r"[,\n]", names.lower()))
    ]
    return list(dict.fromkeys(operation for operation in resolved if operation))
