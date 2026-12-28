import copy
import json

import pytest

from tests.content import shipped_store
from vipmp_docs_mcp.catalog import Catalog
from vipmp_docs_mcp.validator import RequestValidator, parse_body

CATALOG = Catalog(shipped_store().snapshot.bundle)
CREATE_CUSTOMER = "POST /v3/customers"
ORDERS = "POST /v3/customers/{customer-id}/orders"


@pytest.fixture(scope="module")
def check():
    validator = RequestValidator(CATALOG)

    def run(operation, body):
        issues = validator.validate(CATALOG.endpoint(operation), body)
        return [(issue.level.value, issue.path) for issue in issues]

    return run


@pytest.fixture
def customer():
    return copy.deepcopy(CATALOG.request_samples(CATALOG.endpoint(CREATE_CUSTOMER))[0])


@pytest.mark.parametrize(
    "sample",
    CATALOG.bundle.request_examples,
    ids=lambda sample: f"{sample.method} {sample.page.rpartition('/')[2]} {sample.section[-1]}",
)
def test_accepts_every_sample_adobe_publishes(check, sample):
    result = check(f"{sample.method} {sample.path}", json.loads(sample.body))

    assert result == []


def test_an_empty_body_is_not_reported_as_fine(check):
    result = check(CREATE_CUSTOMER, {})

    assert result == [("warning", "resellerId"), ("warning", "companyProfile")]


@pytest.mark.parametrize(
    ("path", "value", "expected"),
    [
        (["companyProfile", "companyName"], "X", "error"),
        (["companyProfile", "companyName"], "Acme <b>", "error"),
        (["companyProfile", "companyName"], "Müller & Söhne", None),
        (["companyProfile", "address", "postalCode"], 95110, "error"),
        (["companyProfile", "address", "postalCode"], "SW1A 1AA", None),
        (["companyProfile", "contacts", 0, "lastName"], "O'Brien", None),
        (["companyProfile", "contacts", 0, "lastName"], "x" * 36, "error"),
        (["companyProfile", "contacts"], {}, "error"),
        (["companyProfile", "contacts"], [], "error"),
    ],
)
def test_checks_nested_values(check, customer, path, value, expected):
    target = customer
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value

    result = {level for level, _ in check(CREATE_CUSTOMER, customer)}

    assert result == ({expected} if expected else set())


def test_reports_unknown_nested_fields_with_a_suggestion(customer):
    customer["companyProfile"]["address"]["postcode"] = "1"

    result = RequestValidator(CATALOG).validate(CATALOG.endpoint(CREATE_CUSTOMER), customer)

    assert [(issue.path, "postalCode" in issue.message) for issue in result] == [
        ("companyProfile.address.postcode", True)
    ]


def test_warns_about_read_only_fields(check, customer):
    customer["status"] = "1000"

    result = check(CREATE_CUSTOMER, customer)

    assert result == [("warning", "status")]


def test_reports_problems_in_each_list_item(check):
    items = [{"extLineItemNumber": 1, "offerId": "A", "quantity": "2", "currencyCode": "USD"}]
    body = {"orderType": "NEW", "currencyCode": "USD", "externalReferenceId": "1"}

    result = check(ORDERS, {**body, "lineItems": items})

    assert result == [("error", "lineItems[0].quantity")]


def test_reports_required_fields(check):
    result = check("POST /v3/reports", {"scope": {"level": "partner"}})

    assert ("error", "datasets") in result


def test_partial_updates_may_leave_fields_out(check):
    result = check("PATCH /v3/customers/{customer-id}", {})

    assert result == []


@pytest.mark.parametrize("text", ["[]", "1", "null", "{", ""])
def test_rejects_bodies_that_are_not_objects(text):
    with pytest.raises(ValueError, match="body"):
        parse_body(text)
