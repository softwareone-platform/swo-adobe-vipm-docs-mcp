# Contributing

Thanks for your interest in contributing. This project is a small, focused MCP server for Adobe VIPMP docs — PRs for bug fixes, parser improvements, new tools/prompts, and docs are welcome.

## Before you open a PR

**Please open an issue first** for anything non-trivial — a new tool, a parser rewrite, a dependency swap. A 10-line issue conversation saves everyone from a rejected PR. Small fixes (typos, obvious bugs, a missing trailing slash in a URL) can go straight to a PR.

## Dev setup

```bash
git clone https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp.git
cd swo-adobe-vipm-docs-mcp

python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

pip install -e ".[dev]"
```

Requires **Python 3.12+**.

## The feedback loop

```bash
# Lint + format — CI gates all four paths
ruff check src/ builder/ tests/ scripts/ examples/
ruff format src/ builder/ tests/ scripts/ examples/

# Tests (no network)
pytest

# End-to-end: starts the installed server over stdio
python scripts/smoke_test.py
```

CI runs all of these on every PR.

## How the code is organised

```
src/vipmp_docs_mcp/
├── server.py          # The tools
├── catalog.py         # Lookups: pages, endpoints, errors, samples
├── validator.py       # Checks request bodies
├── codegen.py         # Writes request code
├── prompts.py         # The prompts
├── tips.py            # Reads content/tips.md
├── logging_config.py  # Log file and cache directory
├── bundle/            # Loads, updates and searches the content
└── data/              # The content shipped with the package
builder/               # Turns Adobe's docs into that content, in CI
```

## The content bundle

Everything the server knows comes from one file, built in CI from Adobe's Markdown.
Parsing stays out of the server so that a parser fix reaches everyone at once, rather
than only those who upgrade.

```
builder/vipmp_content_builder/   # Runs in CI only; not part of the package
├── markdown.py                  # Sections, tables, link rewriting
├── endpoints.py                 # Operations, and which page documents each
├── tables.py                    # Error codes, fields, statuses, validation rules
├── operations.py                # Which endpoint an error table means
├── examples.py                  # Sample request bodies
├── releases.py                  # Release notes
├── checks.py                    # What stops a bundle being published
└── build.py                     # Ties them together
src/vipmp_docs_mcp/bundle/       # Reads the bundle; shipped to users
├── models.py                    # The format, shared with the builder
├── store.py                     # Loads it and updates it in the background
└── search.py                    # Ranks pages
```

Build it locally:

```bash
git clone --filter=blob:none https://github.com/AdobeDocs/VIPMP.git ../VIPMP
PYTHONPATH=src:builder python -m vipmp_content_builder --source ../VIPMP --output /tmp/content
```

[`publish-content.yml`](.github/workflows/publish-content.yml) does the same hourly and
pushes to the `content` branch, which needs no PR or release.

**When it opens an issue**, the title says which of two things happened:

- *Some of the docs are not fully indexed.* The content was published, but a table has a
  layout the builder doesn't know, so its codes or fields are only in the page text. Add
  its column names in `tables.py`, with a test.
- *Content publishing is failing.* Nothing was published, and users keep the last good
  content. Usually a count dropped sharply. If the drop is genuine, run the workflow by
  hand with *accept large drops* ticked.

**To roll back**, disable the workflow, then run it by hand with an older Adobe commit
as `adobe_ref`. Leave it disabled until the problem is fixed, or the next hourly run will
publish the newer content again.

**Changing the format:** servers ignore fields they don't know, so adding one is safe.
Anything else needs a new `FORMAT_VERSION`, which publishes to a new directory and
leaves installed servers on the old one.

`data/index.json` is the old index. Releases up to 0.18 fetch it from `main`, so it stays
there unchanged, but it isn't part of the package.

## Adding a tool or prompt

1. Add the tool to `server.py` with `@_tool("Title")`. Raise `ToolError` for failures, so
   clients see them as errors.
2. Add cases to `tests/test_server.py`, and a row to the table in `README.md`.
   `tests/test_readme.py` fails if the two disagree.
3. For a prompt, use `@mcp.prompt()` in `prompts.py`. `tests/test_prompts.py` checks that
   every tool it names exists.

## Commit style

- Keep messages short and descriptive. Imperative mood ("Add X" not "Added X").
- For anything user-visible, update `CHANGELOG.md` under the `## [Unreleased]` heading.
- We don't require Conventional Commits but short-prefix tags (`fix:`, `feat:`, `docs:`) are welcome.

## Releases

Documentation updates need no release; see above. For code changes:

1. In a PR, set `version` in `pyproject.toml` and move the `Unreleased` entries in
   `CHANGELOG.md` under the new version.
2. After merging, tag that commit:

   ```bash
   git checkout main && git pull
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```

[`publish-pypi.yml`](.github/workflows/publish-pypi.yml) then waits for CI, puts the latest
published content in the package, tests the wheel, publishes it to PyPI and creates the
GitHub Release.

## Dependency updates

[Dependabot](.github/dependabot.yml) opens grouped PRs every Monday for two
ecosystems:

| Group | Covers |
|---|---|
| `runtime-dependencies` | `pyproject.toml` runtime deps — what users resolve on install |
| `dev-dependencies` | test tooling only — affects CI, not the shipped package |
| `github-actions` | actions referenced in `.github/workflows/` |

There is no lockfile in the picture: `uv.lock` is gitignored by design and CI
installs with `pip install -e ".[dev]"`, so updates land in `pyproject.toml`
alone.

Runtime and dev are deliberately separate: a runtime bump changes what
`pip install vipmp-docs-mcp` gives users and deserves closer review than a
pytest bump.

**Adding a dev dependency means updating `dependabot.yml`.** The
`dev-dependencies` group is a hand-written list of name patterns, because
Dependabot doesn't recognise PEP 621 `[project.optional-dependencies]` as
development deps — a `dependency-type: development` group matches nothing here.
Add the new package to both the group's `patterns` and the runtime group's
`exclude-patterns`; `tests/test_dependabot.py` fails if you forget.

Two things to know when reviewing the PRs:

- **A Dependabot merge does not cut a release.** If a dependency bump should ship, tag
  it (see Releases above).
- **`ruff` is capped below the next minor** (`>=0.15.0,<0.17`) because lint
  rules change between minors. Dependabot *will* propose widening that ceiling
  when a new minor lands — it raises the cap rather than leaving ruff alone —
  so treat those PRs as a deliberate decision: check CI is green on the new
  minor before merging, since a rule change can surface fresh findings.

### What Dependabot does *not* cover

Configuring it is not the same as being covered. Verified against a real run
(the job log for the `uv` and `github-actions` jobs), the actual reach is
narrower than the table above suggests:

**Python dependencies are effectively unwatched.** Every dep is declared as an
open-ended range (`pytest>=8.0.0`, `httpx>=0.27.0`), so the newest release
already satisfies the requirement — there is nothing in `pyproject.toml` to
rewrite and no lockfile to re-pin. Dependabot evaluated all five dev packages
and reported `update_not_possible` for each, then `Nothing to update`, even
though newer versions existed. It only ever has something to propose when a
requirement *blocks* the latest — which is why `ruff`, the one capped
dependency, is the only Python PR it has opened.

So a routine dependency bump will not arrive as a PR. If that matters, the
options are committing `uv.lock` (reverses a deliberate decision — see
`.gitignore`) or switching to patch pins (`pytest==9.1.*`). Doing neither is a
defensible choice for a published library; just don't mistake silence for
"everything is current".

**Actions that publish are pinned to commits**, with the version in a comment, because
they handle write access to this repository or to PyPI. Dependabot updates both. The
other workflows use major tags such as `@v7`, so patch releases arrive without a PR.

Dependabot **security** alerts are separate from all of this and still apply
across every dependency regardless of how it's declared.

## Reporting security issues

Please don't open a public issue. See [SECURITY.md](SECURITY.md).

## Code of Conduct

By participating you agree to the terms of the [Code of Conduct](CODE_OF_CONDUCT.md).
