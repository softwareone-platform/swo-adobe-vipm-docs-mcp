# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.19.0] — 2026-12-28

The server now works from Adobe's own Markdown source instead of scraping the website,
which was losing most tables. It has 123 numeric error codes instead of 14, 39 endpoints
instead of 16, complete page text, all current release notes, and the sandbox, Bridge and
AI Kit pages.

### Added
- Documentation updates reach every install within a couple of hours, without a release.
- `validate_vipmp_request` covers every write endpoint for which Adobe publishes a sample,
  and checks nested objects.
- `search_vipmp_docs`, `list_vipmp_docs`: `area`. `get_vipmp_page`: `section`.
  `list_vipmp_releases`: `query`.

### Changed
- `list_vipmp_releases` calls the main stream `production`, not `api_changes`. The
  `earlier` stream is gone; those entries now have dates.
- `get_vipmp_schema` and `list_vipmp_error_codes` return a short list when called without
  a filter.
- Failed calls are marked as errors, and results are no longer sent twice.

### Fixed
- Search ranked long pages first once the cache was warm, so "create order" missed the
  create order page.
- `validate_vipmp_request` passed an empty body, and rejected every last name and postal
  code.
- Generated curl and PowerShell sent the literal text `${VIPMP_ACCESS_TOKEN}`, Python used
  `true` and `null`, and C# sent an empty body.
- `describe_vipmp_endpoint` showed other endpoints' errors, and marked updating a
  subscription as deprecated.
- Being offline no longer slows down every call.

### Removed
- `warm_vipmp_cache`, `vipmp_cache_stats`, `vipmp_cache_clear`, `refresh_vipmp_sitemap` and
  `rebuild_vipmp_index`. There is nothing left for them to manage.
- `get_vipmp_tips` and `list_vipmp_tip_topics`. Only one of the six topics was ever written.
- `VIPMP_DISABLE_REMOTE_INDEX`, replaced by `VIPMP_DISABLE_CONTENT_UPDATES`.
- The Claude Desktop extension (`.mcpb`). Install with `uvx` or `pipx`.

## [0.14.0] — 2026-07-29

Tool output is unchanged, but this release **requires `mcp` 2.x** — see the
migration note below — and the server now advertises its version to clients.
The rest is CI config, a dev script, docs, and internal restructuring.

### Fixed
- **The daily index refresh, broken by the `mcp` 2.0.0 release.** The SDK's
  2.0.0 published on 2026-07-28 and moved `mcp.server.fastmcp.FastMCP` to
  `mcp.server.mcpserver.MCPServer`. `pyproject.toml` pinned `mcp[cli]>=1.0.0`
  with no ceiling, so the next scheduled run resolved 2.0.0 and failed on
  `ModuleNotFoundError: No module named 'mcp.server.fastmcp'` — not in the
  rebuild, which succeeded, but in the **Validate structural invariants**
  step, which imported `STALE_INDEX_FAILURE_FRACTION` from `server.py` and so
  dragged in the whole SDK to read one float.

  Three separate fixes, because the pin was only the trigger:
  the package now targets the 2.0 API, the requirement carries a `<3`
  ceiling, and the validation step no longer imports from `server`.
- **README inaccuracies**, found by a full pass over it and each verified
  against the code rather than read for plausibility:
  - `vipmp_server_info` was **undocumented** — registered, declared in
    `manifest.json` and smoke-tested since 0.10.0, but absent from every tool
    table, so 19 of 20 tools were listed.
  - The tool tables still cited **`get_vipmp_releases`**, removed in 0.12.0 in
    favour of `list_vipmp_releases`.
  - The index section described **three tiers and omitted the
    GitHub-refreshed remote tier** entirely — the 12h-TTL layer that is the
    only reason a PyPI install sees the daily refresh at all. Neither the tier,
    its TTL, its fail-soft behaviour, nor the `VIPMP_DISABLE_REMOTE_INDEX`
    opt-out appeared anywhere. Two nearby paragraphs consequently understated
    reach, claiming only git-source installs pick up index refreshes.
  - The baseline was described as refreshed **weekly**, contradicting the two
    other places that correctly said daily (`23 4 * * *`).
  - `generate_vipmp_request`'s second parameter was documented as `body`; it
    is `body_json`.
  - The Development section ran `ruff check src/ tests/` and no format check,
    so following the README passed locally while CI — which gates `scripts/`
    and `examples/` too — failed. The test suite was described as **56**
    tests; it is 218.
  - The version-pinning example pinned `==0.6.1`, eight minor versions back.
- **Resolved the `index` ↔ `remote_index` import cycle.** `INDEX_SCHEMA_VERSION`
  lived in `index.py` but `remote_index._check_invariants` needed it, so each
  module reached for the other through a function-local import. The constant
  now lives in a leaf module, `index_schema.py`, letting both import it at
  module level; `index.py`'s import of `ensure_fresh` is no longer deferred
  either. The package's module-level import graph is now acyclic. It still
  imports from `vipmp_docs_mcp.index`, so callers — including
  `refresh-index.yml` — are unaffected.
- **A prompt that raises while rendering now reports its cause.** The
  `_rendered_prompts` test helper caught every exception and `pass`ed, so a
  broken template surfaced as a bare "didn't render" with no traceback. Render
  failures are now recorded against the prompt name and asserted on
  explicitly, so the underlying error reaches the test output.
- Removed the dead `_REGEX_ENGINE_NAME` global in `validator.py`, assigned in
  both branches of the `regex`/`re` import fallback and never read.

  > These three came from CodeQL quality alerts. A fourth,
  > `py/ineffectual-statement` on `await maybe_aw` in `fetcher.py`, is a false
  > positive — the await runs the `on_progress` coroutine, as
  > `test_async_progress_callback_awaited` asserts — and is dismissed rather
  > than worked around.

### Added
- **README tool-parity tests** (`tests/test_readme.py`). CI now fails if the
  README omits a tool the server registers or cites one it doesn't — the two
  drifts fixed above, which `tests/test_manifest.py` already caught for
  `manifest.json` but nothing caught for the prose. Both directions were
  mutation-tested against the real drift rather than assumed to work; doing so
  caught two bugs in the check itself (a pattern that silently skipped every
  tool whose name *starts* with `vipmp`, and prompt names counted as stale
  tools).
- **The server now reports its version in the initialize handshake.**
  `MCPServer(version=__version__)` — the installed distribution version, which
  `auto-version-bump.yml` keeps in lockstep with `manifest.json`, so what a
  client sees matches the .mcpb bundle release. FastMCP 1.x had no `version`
  parameter, so the handshake had always sent an empty string —
  `examples/list_tools.py` printed a bare `v` on connect, unnoticed for the
  whole 1.x era. `tests/test_manifest.py` now asserts the handshake version
  is wired to the package metadata and is not empty, alongside the existing
  `manifest.json` ↔ `pyproject.toml` parity check.
- **Dependabot** (`.github/dependabot.yml`) — weekly grouped PRs for the `uv`
  and `github-actions` ecosystems. Runtime and dev Python updates are grouped
  separately so a bump that changes what users resolve on install is reviewed
  apart from test tooling. Dependabot branches are prefixed `dependabot/`, not
  `bot/`, so a merge does not trigger `auto-version-bump.yml`.

  `CONTRIBUTING.md` documents what Dependabot does **not** cover, verified
  against a real run: Python deps are effectively unwatched (open-ended ranges
  plus no committed lockfile leave nothing to rewrite — all five dev packages
  reported `update_not_possible`), actions are watched for major bumps only
  because they're pinned to floating major tags, and
  `pypa/gh-action-pypi-publish@release/v1` is excluded entirely since a branch
  ref has no version to compare.

  The dev/runtime split is by **name pattern**, not `dependency-type`:
  Dependabot doesn't treat PEP 621 `[project.optional-dependencies]` as
  development, so a `dependency-type: development` group matches nothing and
  every dev tool falls into the production group — as `ruff` did on the first
  run. `tests/test_dependabot.py` holds the pattern list to the `dev` extra so
  it can't drift, and `pyyaml` was added to the `dev` extra for it.

### Changed
- **Migrated to the `mcp` 2.0 server API**, and the requirement is now
  `mcp[cli]>=2.0.0,<3` (was `>=1.0.0`, unbounded). The server surface is a
  rename — `FastMCP` → `MCPServer` from `mcp.server.mcpserver`, with
  `.tool()`, `.prompt()` and `.run()` unchanged and `ToolAnnotations` still
  accepting its camelCase aliases — so all 20 tools and 13 prompts register
  and serve identically. The one behavioural break was client-side:
  `InitializeResult.serverInfo` is now `server_info` (2.0 renamed model fields
  to snake_case, and aliases cover construction but not attribute access),
  which affected `scripts/smoke_test.py` and `examples/list_tools.py`.
- **`STALE_INDEX_FAILURE_FRACTION` moved from `server.py` to `index.py`**, next
  to the `parse_errors` and `source_sitemap_size` fields it is measured
  against. `refresh-index.yml`'s validation step imports it from there, so
  the step no longer needs the MCP SDK — an SDK release can't break the
  index refresh again. `vipmp_server_info` reads it from the new location.
- **Removed `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24`** from all seven workflows. It
  was masking the Node 20 deprecation warning that `upload-artifact@v4` and
  `action-gh-release@v2` emitted in `publish-mcpb`; with every action now on a
  natively `node24` major, the override was a no-op.
- **GitHub Actions bumped to current majors** across all seven workflows:
  `checkout` v6→v7, `setup-python` v6→v7, `upload-artifact` v6/v4→v7,
  `setup-node` v5→v7, `github-script` v7→v9, `codeql-action` v3→v4,
  `action-gh-release` v2→v3. `upload-artifact` had drifted apart — v6 in
  `ci.yml` but v4 in `publish-mcpb.yml` and `refresh-index.yml`.
  `create-pull-request@v8` and `gh-action-pypi-publish@release/v1` were
  already current.
- **`ruff check` and `ruff format --check` now gate `scripts/` and
  `examples/`** as well as `src/` and `tests/`, closing the gap that let those
  two drift after 0.12.0 gated only half the tree `CONTRIBUTING.md` asks
  contributors to lint. Formatting brought back into line in the same pass.
- **`scripts/smoke_test.py` derives its expected tool set from
  `manifest.json`** instead of a hardcoded list that had gone stale at 17 of
  20 tools. Together with `tests/test_manifest.py` this closes a triangle:
  the unit test holds manifest ↔ server registrations in sync in-process,
  the smoke test verifies manifest ↔ what the running server serves over
  stdio. A mismatch in either direction now fails; previously an undeclared
  tool was reported as a pass, so the 0.13.1 condition would have gone
  unnoticed here too. `EXPECTED_PROMPTS` was stale the same way (6 of 13) and
  is now complete.
- **`CONTRIBUTING.md`'s "Adding a new tool" checklist now includes declaring
  the tool in `manifest.json`.** Its absence is the root cause of the 0.13.1
  bug.
- **`CONTRIBUTING.md`'s release process rewritten to match reality.** It still
  described building and creating the GitHub release by hand, told maintainers
  to edit a `__version__` that has been derived from package metadata since
  0.11.0, omitted `manifest.json`, and had them push the bump straight to a
  branch that requires PRs. It now documents both paths — automated minor
  releases from `bot/` PRs, and hand-tagged patch releases — what the tag
  triggers in each publish workflow, and that the Release is created with an
  empty body.

## [0.13.1] — 2026-07-27

### Fixed
- **`list_vipmp_status_codes` is now declared in `manifest.json`.** The tool
  shipped in 0.12.0 but was never added to the manifest's `tools` array, which
  is what MCP clients reading the bundle metadata — Claude Desktop among them —
  display as the extension's tool set. The server advertised the tool correctly
  over `tools/list`, so clients that enumerate tools dynamically (Claude Code,
  the `examples/list_tools.py` script) were unaffected; Desktop users simply
  never saw it.

### Added
- **Manifest parity tests** (`tests/test_manifest.py`). CI now fails if
  `manifest.json` omits a tool the server registers, declares one it doesn't,
  ships a tool without a description, or drifts out of version sync with
  `pyproject.toml`. This is the check whose absence let the above go unnoticed
  for two releases.
- **`list_vipmp_status_codes` documented in the README** — added to the
  structured-extractors table and to the list of index-served tools.

## [0.13.0] — 2026-07-27

Data-only release, auto-published by `auto-version-bump.yml` when the daily
refresh PR merged. No code changes.

### Changed
- **Baseline index + sitemap refreshed** from live Adobe docs (PR #27) — three
  new documented codes picked up.

## [0.12.0] — 2026-07-16

### Added
- **`list_vipmp_status_codes(query?)`** — extracts the resource *lifecycle*
  status codes (1000–1026) that describe the state of an account, order, or
  subscription, as distinct from the request-failure codes returned by
  `list_vipmp_error_codes`. Backed by a new `StatusCode` dataclass and
  `extract_status_codes()`, scoped to tables carrying both "Status Code" and
  "Applicable Resources" headers so the per-endpoint HTTP status tables
  (200/400/404…) aren't picked up. Adobe's source typo on codes 1000/1002
  ("Subscription Transfer" for "Subscription, Transfer") is corrected in the
  extractor so the fix survives index rebuilds.

  > This tool was **not declared in `manifest.json`** until 0.13.1, so clients
  > reading the bundle metadata — Claude Desktop among them — did not show it
  > for two releases.
- **CodeQL scanning** (`.github/workflows/codeql.yml`) on push, PR, and a
  weekly schedule, using the `security-and-quality` suite. Complements the
  ruff gates: ruff covers style, CodeQL covers vulnerabilities and deeper
  quality issues.
- **`CODEOWNERS`**.

### Changed
- `INDEX_SCHEMA_VERSION` 4 → 5 to carry `status_codes` in the index snapshot;
  shipped baseline index rebuilt.
- **`ruff format` applied across the repo and gated in CI.** The gate covered
  only `src/` and `tests/`, leaving `scripts/` and `examples/` free to drift.

## [0.11.0] — 2026-07-14

### Added
- **Automated version bump and release** (`auto-version-bump.yml`). When a
  `bot/*` branch PR merges to main, the minor version is bumped in
  `pyproject.toml` + `manifest.json`, committed to main, and tagged
  `vX.(Y+1).0` once CI passes — which is what publishes the refreshed index.
  Note this path only ever produces *minor* bumps; patch releases such as
  0.13.1 need a manual tag.
- **`wait-for-ci` gate** on `publish-mcpb.yml` / `publish-pypi.yml`, so any
  tag push — automated or manual — only publishes after CI has succeeded on
  that commit.

### Fixed
- **`__version__` no longer drifts from the released version.** `__init__.py`
  hardcoded `0.8.0` and was never bumped alongside `pyproject.toml`, so
  `vipmp_server_info` misreported the version for every release from 0.8.0
  onward. It is now derived from `importlib.metadata`, so it cannot drift
  again.

## [0.10.0] — 2026-07-10

### Fixed
- **The daily index refresh now fails loudly when Adobe's sitemap returns too
  few paths.** On 2026-05-13/14 Adobe's `sitemap.xml` returned successfully
  with zero vipmp paths; `build_sitemap()` returned `[]`, `save_sitemap()`
  overwrote the package fallback with `{"entries": []}`, and the run surfaced
  as a bare "0 endpoints invariant" failure rather than naming the sitemap
  fetch as the cause. Adds a `MIN_VIPMP_SITEMAP_PATHS` floor (50; live count
  is ~86) raising `FetchError` with response size, URL count, and root tag;
  refuses to overwrite a healthy sitemap with an empty one; and captures
  Adobe's raw response as a debug artifact on failure.

### Changed
- Baseline index + sitemap refreshed from live Adobe docs (2026-06-11, 06-23,
  06-25) — new endpoint, new error codes, and new dated release entries.

## [0.9.0] — 2026-05-03

### Security / hardening (response to external code review)
- **Curl snippets now use a heredoc body** (`codegen.py`). The previous
  `-d '{...}'` form silently broke whenever a JSON string value
  contained an apostrophe. The new `--data-binary @- <<'JSON'` form
  passes the body verbatim, so any byte (including `'`, `` ` ``, `$`)
  is safe.
- **Async fetcher now retries transient failures** (`fetcher.py`). The
  parallel fetch path used by `warm_vipmp_cache` and `build_index`
  previously surfaced 503/429/timeouts as immediate per-page failures;
  it now uses the same tenacity policy as the sync path (3 attempts,
  exponential backoff, retry only on transient transport/5xx/429).
- **Shared `run_async` helper** (`fetcher.py`). Both `build_index` and
  `warm_vipmp_cache` now dispatch their parallel fetch through one
  helper that probes for a running event loop and isolates work in a
  worker thread when needed. Removes the bare `asyncio.run` in
  `warm_vipmp_cache` that would have raised under any future MCP
  runtime that drives sync tools inside the loop thread.
- **Public cache write APIs** (`cache.py`). New `DocsCache.put` and
  `DocsCache.put_many` replace the private `_entries`/`_load`/`_save`
  reach-around in `warm_vipmp_cache`. `put_many` issues one atomic
  write for the whole batch instead of fsync-per-page.
- **Remote-index structural invariants** (`remote_index.py`). Before
  overwriting the cached copy, the GitHub-refreshed tier now checks
  `schema_version` matches the expected value and that
  `endpoints`/`error_codes`/`schemas` exceed conservative floors (10 /
  20 / 5). Mass-deletion-style poisoning of `main` is rejected and the
  existing cached/baseline copy is preserved. Defense-in-depth, not a
  substitute for signing.
- **Refresh workflow validates the rebuilt index**
  (`refresh-index.yml`). A new step runs the same invariants plus a
  parse-error fraction check (≥25% aborts, mirroring
  `STALE_INDEX_FAILURE_FRACTION` in `server.py`) before opening the
  auto-merged PR. A regression now fails the workflow loud rather than
  landing on `main` and propagating to downstream installs within 12h
  via the github-remote tier.

## [0.8.0] — 2026-04-21

### Added
- **Training curriculum.** Seven new prompts grounded in Adobe's live
  docs, intended for new developers and technical product managers
  alike:
  - `start_vipmp_learning(role?, goal?)` — friendly router that asks
    the learner's role and goal and suggests the right walkthrough.
  - `learn_customer_lifecycle`, `learn_ordering_flow`, `learn_3yc`,
    `learn_subscriptions_and_renewals`, `learn_returns_and_refunds`,
    `learn_auth_and_sandbox` — six walkthroughs, each teaching one
    area with the promise that every claim grounds in Adobe's
    fetched docs.
- **SoftwareOne operational tips.** Two new tools expose a dedicated
  surface for commercial rules, gotchas, and field-experience notes
  that Adobe's reference docs don't cover:
  - `get_vipmp_tips(topic)` — return SWO-authored tips for a topic
    (case- and punctuation-tolerant match). When no tips are
    available for a topic, lists the topics that do have tips so the
    user can pick one.
  - `list_vipmp_tip_topics()` — discovery call; lists the H2 topics
    available in the tips file.
- **`src/vipmp_docs_mcp/content/tips.md`** — human-authored tips file
  shipped with the package. First entry covers the
  `globalSalesEnabled` flag: what it does, Commercial-segment-only
  constraint, the Morocco-under-US-distributor example, and the
  asymmetric mutability rule (enabling unrestricted; disabling
  requires no active subscriptions in deployment locations). Other
  section headings are placeholder TODOs — every H2 addition becomes
  a new topic under `get_vipmp_tips`.
- **`src/vipmp_docs_mcp/tips.py`** — thin loader (`load_tips`,
  `get_tip_section`, `list_tip_topics`). Case-insensitive and
  punctuation-tolerant heading match.
- Walkthrough prompts close with a signpost pointing at the tips
  tool, so learners discover the SWO-contributed surface without it
  cluttering the Adobe-grounded teaching.

### Design notes
- The training and tips features are deliberately separate surfaces.
  Five iterations of trying to weave SWO-specific content directly
  into the walkthrough prompts produced consistently degraded output:
  the LLM either treated the injected text as ambient context and
  wrote past it, or followed the resulting stricter directives in
  ways that flattened the pedagogy. Splitting the two by user intent
  — walkthroughs ground in Adobe's docs; tips surface on explicit
  request — lets each mechanism do what it's good at.

### Internal
- New tests: `tests/test_tips.py` (13 tests covering the loader and
  topic list), `tests/test_prompts.py` rewritten around walkthrough
  invariants (the Adobe-sole-source directive and the tips signpost
  must appear on every walkthrough).
- README: new "SoftwareOne operational tips" tools section and
  rewritten training-curriculum subsection.
- `manifest.json` lists the two new tips tools.
- `.gitignore` now ignores `uv.lock` (auto-generated by
  `uv run --directory` dev workflows; not committed).

## [0.7.2] — 2026-04-20

### Changed
- **Retired the hand-curated path list in `sitemap.py`** (GitHub issue
  #6). 46 of the 72 entries used underscore-separated slugs that
  Adobe migrated off, so the list was drifting unusable. The module
  now ships only what's still valuable: `SitemapEntry`, `normalize_path`,
  and `CURATED_TAGS` — a `{last-path-segment: [tags]}` dict that
  `merge_curated_tags` applies to Adobe-sourced entries for richer
  search recall. Existing search/listing behaviour is preserved because
  the tag lookup was already keyed on hyphen-normalised last segments.
- **`get_active_sitemap` has a new tier chain.** Old: per-user cache
  → hand-curated list. New: per-user cache → package-shipped
  `data/sitemap.json` → empty. The middle tier is new — a
  freshly-generated sitemap ships with every wheel so fresh installs
  get a current sitemap with zero network on first run. Daily CI
  refreshes it alongside `data/index.json`.

### Added
- **`src/vipmp_docs_mcp/data/sitemap.json`** — package-shipped
  sitemap fallback. 86 entries, hyphen paths, curated tags merged.
  Regenerated daily by `refresh-index.yml`.
- **`tests/test_autositemap.py`** — covers the new tier chain
  (user-cache wins, package fallback, corrupt-cache fallthrough,
  schema mismatch handling) and `merge_curated_tags` behaviour
  against `CURATED_TAGS`.

### Removed
- `sitemap.SITEMAP` (retired — was drifting from Adobe's slug
  convention and is no longer a reliable fallback).
- `sitemap.known_paths` and `sitemap.find_by_path` (only caller was
  the hand-curated fallback in server.py, which was retired too).
- `autositemap._build_curated_tag_index` (folded into
  `merge_curated_tags` now that the source is a dict, not a list).

### Internal
- `server._find_by_path` no longer falls back to the hand-curated list
  (there isn't one anymore). Simpler; returns `None` when the active
  sitemap doesn't contain the path, and callers already tolerated that.
- `refresh-index.yml` now regenerates `data/sitemap.json` before the
  index rebuild and includes both in the bot-authored PR. Diff
  detection ignores timestamps on both files.

## [0.7.1] — 2026-04-20

### Fixed
- **`rebuild_vipmp_index` crashed with "asyncio.run() cannot be called
  from a running event loop"** when invoked as an MCP tool (GitHub
  issue #4). The inner `asyncio.run` in `build_index()` assumed no
  surrounding event loop, which is true for CI scripts and the REPL
  but false for every MCP client (VS Code, Claude Desktop, etc.) where
  the server runs inside an active loop. Now guarded: if a loop is
  already running, the parallel fetch is isolated in a short-lived
  thread with its own fresh loop.
- **CI-built indexes were mostly empty** because the hand-curated
  fallback in `sitemap.py` still uses underscore-separated paths
  (`/vipmp/docs/reseller_account/…`) while Adobe's live docs have
  migrated to hyphens (`/vipmp/docs/reseller-account/…`). GitHub
  Actions runners have no persisted `sitemap.json` on first use, so
  `build_index()` fell back to the stale list → mostly-404 fetches →
  5-endpoint indexes. The github-remote tier then shipped those to
  every user. `build_index()` now refreshes the sitemap from Adobe's
  live XML before fetching pages; if Adobe is unreachable it falls
  back as before. Follow-up: retire or update the underscore paths
  in `sitemap.py` — tracked separately.

### Added
- **Stale-index warning in `vipmp_server_info`.** When the active
  index has fewer than 30 endpoints (healthy builds carry hundreds),
  the diagnostic now leads with a `⚠️ index looks incomplete` banner
  and tells the user to run `rebuild_vipmp_index`. Balint's report
  (issue #4) was slow to diagnose partly because `5 endpoints`
  didn't obviously read as broken.

### Internal
- New regression test: `build_index()` is now exercised from inside
  `asyncio.run(...)` (pytest-asyncio auto-mode) so the loop-nesting
  bug can't re-land silently. Added a second test covering the
  best-effort sitemap refresh: if Adobe's XML is unreachable, the
  build completes against the currently-active sitemap.

## [0.7.0] — 2026-04-19

### Added
- **Claude Desktop extension packaging.** The repo now ships as a
  `.mcpb` bundle via a new `.github/workflows/publish-mcpb.yml` workflow
  that runs on every `v*` tag push. Uses `server.type: "uv"` so the
  bundle itself is tiny (~85 kB) — dependencies resolve from
  `pyproject.toml` via `uv` on the user's machine. Manifest enumerates
  all 17 tools for the extension UI. Sideloaded `.mcpb` files do not
  auto-update (that's Anthropic-directory-only), so the workflow
  enforces tag ↔ pyproject ↔ manifest version parity to keep the
  artefact and the PyPI release aligned.
- **GitHub-refreshed remote-index tier.** New
  `src/vipmp_docs_mcp/remote_index.py` fetches the current
  `data/index.json` from `main` on raw.githubusercontent.com and uses
  it when it's fresher than the baseline shipped in the installed
  wheel. 12-hour TTL, ETag revalidation (304 costs no bandwidth),
  atomic writes. `resolve_active_index()` in `index.py` now walks four
  tiers: user-local rebuild → github-remote → package baseline →
  live-extraction fallback. Merging the daily `refresh-index` PR is now
  enough to put fresh data on users' machines within 12 h — no PyPI
  release or `uvx` cache dance required.
- **`VIPMP_DISABLE_REMOTE_INDEX`** environment variable for
  deterministic runs (tests, air-gapped environments, forensic
  debugging). When set to a truthy value, the remote tier is skipped
  and the package baseline is used directly.
- **`vipmp_server_info` now reports the active index tier** and the
  remote-index cache state (fetched-at, TTL, URL, opt-out status) so
  users can see which source their tool results are coming from.

### Internal
- `index.py` gains `ActiveIndex` (snapshot + source label + path) and
  `resolve_active_index()`. `get_active_index()` is retained as a
  backwards-compatible wrapper — all seven existing callers in
  `server.py` keep working without changes.
- Remote-index tier is always stale-OK: any transport error, non-JSON
  response, or unexpected exception falls back to whatever is on disk
  and, failing that, to the package baseline. Never raises.
- Added 21 new tests (17 in `tests/test_remote_index.py` covering
  opt-out, fresh fetch, 304 revalidation, TTL short-circuit, network
  failure fallback, and status reporting; 4 in `tests/test_index.py`
  covering tier priority).

## [0.6.1] — 2026-04-18

### Added
- **PyPI publishing.** New `.github/workflows/publish-pypi.yml` workflow
  publishes to PyPI on every `v*` tag push using **Trusted Publishing**
  (OIDC) — no API tokens to rotate. Verifies the wheel includes
  `data/index.json` and that the git tag matches the package version
  before publishing.
- **README install snippet** simplified to `uvx vipmp-docs-mcp`
  (PyPI-backed). The git-source snippet is still documented for
  bleeding-edge installs but flagged with a Windows-PATH caveat — Claude
  Desktop's subprocess often can't find git, which broke the install
  for at least one user who tried the v0.6.0 snippet.

### Changed
- **Removed redundant `force-include` block** from `pyproject.toml`'s
  hatchling config. It was duplicating `data/index.json` into the
  wheel, triggering a build warning. The default `packages` directive
  already ships everything under the package directory.

### Internal
- Bumped to v0.6.1 to mark the first PyPI-published release. No code
  changes.

## [0.6.0] — 2026-04-18

### Added
- **Parallel async fetcher** — new `async_fetch_many` in `fetcher.py`
  uses `httpx.AsyncClient` with a 5-way semaphore. `warm_vipmp_cache`
  and `build_index` use it. Cold rebuild dropped from **38s to 6.6s
  (5.7x faster)**. Includes the same trailing-slash fallback and content
  sanity check as the sync fetcher; per-path failures are isolated so
  one bad page doesn't abort a batch.
- **Adobe-published validation regex enforcement** — extracts the
  `Field Name | Resource | Regular Expression` table from
  `/vipmp/docs/references/validations` and checks every string field in
  a body against the matching rule. Cross-cutting: a rule for
  `firstName` (defined on the Contact resource) fires even when
  validating a Customer body. Works for `companyName`, `firstName`,
  `lastName`, and `postalCode` today; auto-extends as Adobe documents
  more.
- **Java → Python regex translator** — Adobe ships regexes as Java
  source string literals (doubled backslashes); we now un-escape them
  correctly. Uses the third-party `regex` package (added as a runtime
  dependency) for full Unicode property support (`\\p{L}`, `\\p{N}`),
  with a graceful ASCII fallback if `regex` isn't available.

### Changed
- **Index schema bumped to v4** — adds `validations: list[ValidationRule]`
  to `IndexSnapshot`. v0.5.x indexes are transparently discarded and
  rebuilt.
- **Baseline index rebuilt** — 21 endpoints, 65 error codes, 18 schemas,
  17 releases, **4 validation rules**.
- **Build performance:** `build_index` uses parallel fetching (was
  serial). `warm_vipmp_cache` likewise.

### Tests
- 24 new tests across `test_async_fetcher.py` and `test_validations.py`.
- Full suite now **138 tests** passing in ~4 seconds.

## [0.5.0] — 2026-04-18

### Added
- **`vipmp_server_info`** tool — diagnostic dump: package version,
  Python version, index age + counts (endpoints / errors / schemas /
  releases / deprecations), sitemap size, cache stats, log file path,
  and a "Tips" section pointing at the right tool when something looks
  off. First call when debugging.
- **`Literal` types for closed-set arguments** — `section` on
  `list_vipmp_releases`, `method` on `describe_vipmp_endpoint`, and
  `language` on `generate_vipmp_request` are now declared as `Literal[...]`.
  Surfaces in the tool's JSON schema as `enum: [...]`, so MCP clients
  can render them as dropdowns (and reject invalid values before they
  reach the server).

### Changed
- **Sharper error messages** across `server.py` and `validator.py` —
  empty-result paths and fetch failures now tell the caller exactly
  what to do next. Examples:
  - `get_vipmp_page` fetch failure → suggests `refresh_vipmp_sitemap` /
    `list_vipmp_docs` and explains the retry behaviour.
  - "No error codes matched query" → suggests dropping the filter,
    using a substring, or rebuilding the index.
  - "No request schema extracted" → suggests `get_vipmp_page` and
    `get_vipmp_code_examples` for the same path.
- **CONTRIBUTING.md release checklist** — added a "refresh dev
  dependencies" step (`pip install -e ".[dev]" --upgrade`) before
  pre-tag lint, so future hotfixes like v0.4.1 don't recur from local
  / CI ruff drift.

### Considered, deferred
- **Structured output** for `validate_vipmp_request` — FastMCP supports
  it via TypedDict return types, but adopting it would replace the
  current Markdown output with auto-generated text (less readable for
  humans). Will revisit if any agent integration explicitly needs
  programmatic issue lists.
- **Prompt argument completion** — MCP spec scopes
  `completion/complete` to prompts and resource templates, not tool
  args. Our prompts currently don't have closed-set arguments worth
  completing.

## [0.4.1] — 2026-04-18

### Fixed
- CI lint failures on ruff 0.15 that didn't fire on the older ruff
  version pinned locally. Addressed by:
  - Replacing a trivial `if`/`else`-block with a `value or fallback`
    expression in `codegen.py` (SIM108).
  - Combining nested `with patch(...):` statements in
    `tests/test_codegen.py` (SIM117).
  - Prefixing an unused unpacked variable with `_` in
    `tests/test_validator.py` (RUF059).
  - Re-sorting import blocks in both new test files (I001).

### Changed
- **Pinned `ruff>=0.15.0,<0.16`** in the dev extras so local and CI see
  the same rule set. Avoids the kind of surprise where a working local
  pre-commit run passes but CI fails on newly-enabled rules.

## [0.4.0] — 2026-04-18

### Added
- **`describe_vipmp_endpoint(method, path)`** — one-shot endpoint profile:
  returns the request schema, documented error codes, release-note
  mentions, and cross-references to code examples + validation in a
  single call. Replaces 4 chained tool invocations with one coherent
  view. Index-backed; closed-world.
- **`validate_vipmp_request(endpoint, body_json)`** — programmatic
  validator that cross-checks a JSON body against the documented schema.
  Detects unknown fields (warning), missing required fields (error),
  type mismatches (error), constraint violations like "Max: 35 characters"
  or numeric maxes (error), nested objects not recursively validated
  (info), and usage of deprecated fields (warning). Turns the
  `review_request_body` prompt workflow into a real programmatic tool.
- **`generate_vipmp_request(endpoint, body?, language?)`** — emits a
  runnable code snippet for an endpoint in one of four languages:
  `curl` (default), `powershell` (Invoke-RestMethod), `python` (httpx),
  `csharp` (HttpClient). When no body is supplied, builds a placeholder
  body from the schema so the snippet shows the full shape the developer
  needs to fill in. Skips read-only fields automatically.
- **Deprecation tracking** — extractors now scan for deprecation markers
  ("deprecated", "will be removed", "no longer supported", "sunset",
  "end of life") and tag endpoints and schema fields with a
  `deprecated: bool` + `deprecation_note: str | None`. Used by
  `describe_vipmp_endpoint` (flags deprecated endpoints with a banner)
  and `validate_vipmp_request` (warns when a deprecated field is used).

### Changed
- **Index schema bumped to v3.** Adds `deprecated` + `deprecation_note`
  to `Endpoint`; adds `deprecated` to `SchemaField`. Any on-disk index
  from v0.3.x is transparently discarded and rebuilt.
- **Server instructions** rewritten to guide Claude toward the new
  endpoint-centric tools before falling back to generic doc search.
- **Code snippet placeholder body** now includes all non-read-only
  fields when no field is explicitly required (Adobe's docs don't always
  mark required fields), so developers see the full shape instead of
  an empty body.

## [0.3.2] — 2026-04-18

### Added
- **`CHANGELOG.md`** — you're reading it.
- **`CONTRIBUTING.md`** — dev-environment setup, test/lint workflow, PR guidelines.
- **`CODE_OF_CONDUCT.md`** — Contributor Covenant 2.1.
- **Test coverage reporting** via `pytest-cov`. Coverage runs in CI and an XML
  report is uploaded as a workflow artifact.
- **`examples/`** directory — runnable Python scripts demonstrating how to
  talk to the server programmatically via the MCP client SDK (useful for
  CI, automation, and non-Claude consumers).
- **README badges** — CI status, Python versions, license, MCP protocol.

## [0.3.1] — 2026-04-18

### Added
- **MCP tool annotations** on all 13 tools: `title`, `readOnlyHint`,
  `destructiveHint`, `idempotentHint`, `openWorldHint`. Lets well-behaved
  clients auto-approve read-only calls and confirm before destructive ones,
  and satisfies the Anthropic Connectors Directory submission requirements.

### Changed
- Each tool now carries a human-readable `title` distinct from its
  programmatic name.

## [0.3.0] — 2026-04-18

### Added
- **First-class release-notes tracking** — new `list_vipmp_releases(since, section, limit)`
  tool serving dated, structured entries from Adobe's release notes. Three
  sections tracked separately: `api_changes` (production API), `sandbox`
  (Sandbox environment-specific), `upcoming`.
- **Pre-built structured index** shipped with the package
  (`src/vipmp_docs_mcp/data/index.json`). Structured tools now answer in
  single-digit milliseconds instead of re-parsing HTML on every call.
- **`rebuild_vipmp_index` tool** — rebuild the index locally from live
  Adobe docs (~60s).
- **Two new MCP Prompts** — `summarize_recent_changes(since, area)` and
  `check_feature_status(feature)`, both release-aware.
- **Daily `refresh-index.yml` GitHub Action** — rebuilds the shipped
  baseline from live Adobe docs and opens a PR on structural change.
  Unchanged days produce nothing.
- **Weekly `link-check.yml` GitHub Action** — validates every sitemap
  path resolves and opens an issue on 404s.
- **Structured extractors**: `list_vipmp_endpoints`, `list_vipmp_error_codes`,
  `get_vipmp_schema`, `get_vipmp_code_examples` — all index-backed.
- **Content-aware search** — `search_vipmp_docs` now ranks on cached
  page content in addition to title/tag matches; search results use
  section- or paragraph-level truncation instead of blunt character cutoffs.
- **Disk-backed cache** with 24-hour TTL and `If-None-Match` / ETag
  revalidation. Stale entries are revalidated cheaply; 304 responses
  just bump the timestamp.
- **Auto-sitemap** from Adobe's published `/sitemap.xml`. Handles their
  path migration (underscores → hyphens) that was causing ~60 404s on
  the old hand-curated sitemap.
- **`refresh_vipmp_sitemap` tool** — rebuild the sitemap from Adobe's
  published sitemap.
- **Tenacity-based HTTP retries** with exponential backoff for transient
  5xx / 429 / timeouts.
- **Trailing-slash fallback** in the fetcher — Adobe's docs site is
  inconsistent (some paths 200 only without trailing slash, others only
  with). The fetcher transparently tries both.
- **Content sanity check** — requests that don't contain the expected
  markers (login walls, CDN errors) fail loud instead of returning garbage.
- **`warm_vipmp_cache` tool** — pre-fetch every sitemap page so content
  search has strong recall on all pages.
- **`vipmp_cache_stats` / `vipmp_cache_clear` tools** — operational
  introspection and invalidation.
- **78-test pytest suite** with mocked `httpx`. Runs in under 3 seconds.
- **End-to-end smoke test** (`scripts/smoke_test.py`) over real MCP
  stdio transport.
- **Structured file logging** to a rotating log file in the user's cache
  directory.
- **`pyproject.toml` + hatchling build** replacing `requirements.txt`.
  Adds `uvx`-installable console script entry point (`vipmp-docs-mcp`).
- **CI workflow** — lint + tests on Python 3.12 and 3.13 matrix.
- **Apache 2.0 license** + `NOTICE` file with Adobe trademark disclaimer.

### Changed
- **Restructured** from a single-file `server.py` into a proper Python
  package (`src/vipmp_docs_mcp/`). Every module is independently testable.
- Path normalization now canonicalizes to no-trailing-slash (was
  trailing-slash-required). Fetcher retries the opposite variant on 404
  so existing consumers aren't affected.
- `search_vipmp_docs` output — section-relevance-ranked instead of
  first-6000-chars.

### Removed
- `get_vipmp_releases()` — replaced by the richer `list_vipmp_releases`
  (date + section filterable, served from index).
- Hand-curated `SITEMAP` as primary source — now used only as a fallback
  when the persisted auto-generated sitemap is missing.

### Fixed
- ~60 404s caused by Adobe's underscore-to-hyphen path migration.
- `<br />` tags encoded as literal text (`&lt;br /&gt;`) in Adobe's
  table cells are now parsed into line breaks.

[Unreleased]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.14.0...HEAD
[0.14.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.13.1...v0.14.0
[0.13.1]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.7.2...v0.8.0
[0.7.2]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.3.2...v0.4.0
[0.3.2]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/softwareone-platform/swo-adobe-vipm-docs-mcp/releases/tag/v0.3.0
