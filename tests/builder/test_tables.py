import re

import pytest
from vipmp_content_builder import tables
from vipmp_content_builder.markdown import parse_sections


def table(*rows, heading=""):
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    lines.insert(1, "|---" * len(rows[0]) + "|")
    return parse_sections(f"{heading}\n\n" + "\n".join(lines))[-1]


def test_reads_the_main_error_table():
    section = table(
        ("Error Code", "Message", "Applicable API calls", "HTTP Status Code"),
        ("1114", "Invalid Distributor", "Create Reseller Account", "400"),
    )

    result = tables.error_codes("/p", section)[0]

    assert (result.code, result.message, result.operations, result.http_status) == (
        "1114",
        "Invalid Distributor",
        "Create Reseller Account",
        "400",
    )


def test_reads_the_endpoint_error_table():
    section = table(
        ("Endpoint", "Error Code", "Error Response", "Reason"),
        ("POST/v3/customers/<id>", "1117", "400 BAD REQUEST", "Coterm date too far"),
    )

    result = tables.error_codes("/p", section)[0]

    assert (result.endpoints, result.message, result.response) == (
        ["POST /v3/customers/{customer-id}"],
        "Coterm date too far",
        "400 BAD REQUEST",
    )


def test_links_reason_codes_to_their_parent():
    section = table(
        ("REASON_CODE", "Description", "Action required"),
        ("INELIGIBLE_MARKET_SEGMENT", "Offer expired", "Use another offer"),
        heading="## 2129 Ineligible Purchase REASON_CODE List",
    )

    result = tables.error_codes("/p", section)[0]

    assert (result.parent_code, result.resolution) == ("2129", "Use another offer")


def test_skips_error_rows_without_a_code():
    section = table(("Error Code", "Message"), ("Existing authentication errors", "See above"))

    result = tables.error_codes("/p", section)

    assert result == []


def test_reads_property_qualifiers():
    section = table(
        ("Property", "Type", "Description", "Range/Limits"),
        ("status (read only)", "String", "State", "4 characters"),
        ("tag", r"String \<br /\>Optional", "Label", ""),
    )

    result = tables.field_tables("/p", section)[0].fields

    assert [(field.name, field.type, field.required, field.read_only) for field in result] == [
        ("status", "String", None, True),
        ("tag", "String", False, False),
    ]


@pytest.mark.parametrize(
    ("header", "answer", "expected"),
    [
        ("Required", "Yes", True),
        ("Not Null", "No", False),
        ("Mandatory?", "Yes", True),
        ("Is it mandatory?", "", None),
    ],
)
def test_reads_every_required_column(header, answer, expected):
    section = table(("Parameter", "Type", header), ("limit", "Integer", answer))

    result = tables.field_tables("/p", section)[0].fields[0]

    assert result.required is expected


@pytest.mark.parametrize(
    ("description", "expected"),
    [("**Required**. The type.", True), ("Required for returns", None), ("The type", None)],
)
def test_reads_required_from_descriptions(description, expected):
    section = table(("Parameter", "Description"), ("Accept", description))

    result = tables.field_tables("/p", section)[0].fields[0]

    assert result.required is expected


def test_separates_lifecycle_statuses_from_http_statuses():
    http = table(("Status Code", "Description"), ("201", "Created"))
    lifecycle = table(
        ("Status Code", "Description", "Applicable Resources"),
        ("1000", "Active", "Order, Subscription Transfer"),
    )

    result = [tables.status_codes("/p", section) for section in (http, lifecycle)]

    assert [[code.resources for code in codes] for codes in result] == [
        [],
        ["Order, Subscription, Transfer"],
    ]


def test_validation_rules_are_usable_patterns():
    markdown = r"""
| Field Name | Resource/Object | Regular Expression (Java String) | Notes |
|---|---|---|---|
| companyName | CompanyProfile | `^[\\w &\\\"-]{4,80}$` | |
| lastName | Contact | See the regular expression given in the following section. | |
| postalCode | Address | Varies based on country. | |

```java
NAME_REGEX = "^[\\w']{1,35}$";
```
"""

    result = {rule.field: rule for rule in tables.validation_rules("/p", parse_sections(markdown))}

    assert re.fullmatch(result["companyName"].pattern, 'Smith & "Co"')
    assert re.fullmatch(result["lastName"].pattern, "O'Brien")
    assert result["postalCode"].pattern == ""


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        (("Failure endpoint reason", "Data type"), False),
        (("Error code family", "Meaning"), True),
        (("Setting", "Data type"), True),
        (("Discount level", "Number of licenses"), False),
        (("Parameter", "Data type"), False),
    ],
)
def test_flags_unknown_layouts_that_look_like_api_data(headers, expected):
    section = table(headers, ("a", "b"))

    result = tables.is_unrecognised(section.tables[0])

    assert result is expected
