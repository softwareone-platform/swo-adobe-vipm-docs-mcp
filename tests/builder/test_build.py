import json
import subprocess
import sys

import pytest
from vipmp_content_builder import __main__ as cli
from vipmp_content_builder import checks
from vipmp_content_builder.build import build_bundle

from vipmp_docs_mcp.bundle.models import ContentBundle


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "adobe"
    pages = {
        "config.md": "- navigation",
        "docs/index.md": "# Introduction\n\nWelcome",
        "docs/create-order.md": "# Create order\n\nUse `POST /v3/customers/<id>/orders`.",
        "sandbox/index.md": "---\ntitle: Sandbox\n---\nTry it",
    }
    for name, text in pages.items():
        file = root / "src/pages" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "-c", "commit.gpgsign=false", "commit", "-qm", "docs"], check=True)
    return root


@pytest.fixture
def run_cli(monkeypatch, source, tmp_path):
    def run(*extra):
        output = tmp_path / "out"
        arguments = ["builder", "--source", str(source), "--output", str(output), *extra]
        monkeypatch.setattr(sys, "argv", arguments)
        return cli.main(), output / "v1"

    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    return run


@pytest.fixture
def no_minimums(monkeypatch):
    monkeypatch.setattr(checks, "MINIMUM_COUNTS", dict.fromkeys(checks.MINIMUM_COUNTS, 0))


def test_builds_pages_with_site_paths_titles_and_areas(source):
    result, _ = build_bundle(source)

    assert [(page.path, page.title, page.area) for page in result.pages] == [
        ("/vipmp/docs/create-order", "Create order", "api"),
        ("/vipmp/docs", "Introduction", "api"),
        ("/vipmp/sandbox", "Sandbox", "sandbox"),
    ]
    assert len(result.source_commit) == 40


def test_bundle_survives_serialisation(source):
    bundle, _ = build_bundle(source)

    result = ContentBundle.from_mapping(json.loads(json.dumps(bundle.to_mapping())))

    assert result == bundle


def test_too_little_content_is_not_published(run_cli):
    code, directory = run_cli()

    result = (code, directory.exists())

    assert result == (1, False)


def test_unchanged_content_is_not_republished(run_cli, no_minimums, capsys):
    _, directory = run_cli()

    code, _ = run_cli("--previous", str(directory / "content.json"))

    assert code == 0
    assert capsys.readouterr().out.endswith("unchanged\n")


def test_reports_sharp_drops(source, no_minimums):
    bundle, _ = build_bundle(source)
    previous, _ = build_bundle(source)
    previous.pages = previous.pages * 2

    result = checks.find_problems(bundle, previous)

    assert result == ["pages fell from 6 to 3"]


def test_publishes_despite_an_unknown_table_and_says_so(
    source, run_cli, no_minimums, monkeypatch, tmp_path
):
    page = source / "src/pages/docs/new.md"
    page.write_text("# New\n\n| Error code family | Meaning |\n|---|---|\n| 11xx | Bad |")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))

    code, directory = run_cli()

    outputs = (tmp_path / "output").read_text().splitlines()
    assert (code, outputs[:2]) == (0, ["changed=true", "gaps=true"])
    assert "11xx" in (directory / "content.json").read_text(encoding="utf-8")
