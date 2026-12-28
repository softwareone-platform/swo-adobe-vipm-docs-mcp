import pytest

from vipmp_docs_mcp import tips

FILE = """# Tips

## How to contribute

Write things.

## Customer lifecycle

- First tip

---

_More topics to capture (TODO):_

- _Something_

## Ordering flow

_TODO. Worth capturing here:_

- _Something_
"""


@pytest.fixture(autouse=True)
def _tips_file(monkeypatch, tmp_path):
    path = tmp_path / "tips.md"
    path.write_text(FILE, encoding="utf-8")
    monkeypatch.setattr(tips, "TIPS_PATH", path)


@pytest.mark.parametrize(
    "topic", ["Customer lifecycle", "customer_lifecycle", "CUSTOMER-LIFECYCLE"]
)
def test_finds_a_topic_and_leaves_out_todos(topic):
    result = tips.get_tip_section(topic)

    assert result == "- First tip"


@pytest.mark.parametrize("topic", ["Ordering flow", "Unknown", ""])
def test_topics_without_tips_are_missing(topic):
    result = tips.get_tip_section(topic)

    assert result is None


def test_lists_only_topics_with_tips():
    result = tips.list_tip_topics()

    assert result == ["Customer lifecycle"]


def test_survives_a_missing_file(monkeypatch, tmp_path):
    monkeypatch.setattr(tips, "TIPS_PATH", tmp_path / "missing.md")

    result = (tips.get_tip_section("x"), tips.list_tip_topics())

    assert result == (None, [])
