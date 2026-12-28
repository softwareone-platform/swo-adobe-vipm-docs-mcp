import json
import threading

import httpx
import pytest

from vipmp_docs_mcp.bundle import store as store_module
from vipmp_docs_mcp.bundle.models import ContentBundle, Manifest, Page
from vipmp_docs_mcp.bundle.store import ContentStore, start_updates

URL = "https://content.test/v1"
OLD, CURRENT, NEW = (f"2026-0{month}-01T00:00:00+00:00" for month in (1, 2, 3))


def serialise(built_at):
    page = Page("/vipmp/docs/x", "X", "api", f"built {built_at}")
    return json.dumps(ContentBundle(1, built_at, "abc", built_at, [page]).to_mapping()).encode()


@pytest.fixture
def cached(tmp_path):
    return tmp_path / "cache" / "content.json"


@pytest.fixture
def make_store(tmp_path, cached):
    def make():
        baseline = tmp_path / "baseline.json"
        baseline.write_bytes(serialise(CURRENT))
        return ContentStore(baseline, cached, URL)

    return make


@pytest.fixture
def publish(httpx_mock):
    def add(built_at, content=None):
        good = serialise(built_at)
        bundle = ContentBundle.from_mapping(json.loads(good))
        manifest = Manifest.describe(bundle, good).to_mapping()
        httpx_mock.add_response(url=f"{URL}/manifest.json", json=manifest)
        if built_at > CURRENT:
            httpx_mock.add_response(url=f"{URL}/content.json", content=content or good)

    return add


def test_switches_to_newer_content_and_keeps_it(make_store, publish):
    store = make_store()
    publish(NEW)

    result = store.refresh()

    assert result is True
    assert store.snapshot.bundle.built_at == NEW
    assert make_store().snapshot.origin == "update"


def test_does_not_go_back_to_older_content(make_store, publish):
    store = make_store()
    publish(OLD)

    result = store.refresh()

    assert (result, store.snapshot.bundle.built_at) == (False, CURRENT)


@pytest.mark.parametrize("content", [b"{}", b"truncated"])
def test_rejects_content_that_does_not_match_the_manifest(make_store, publish, cached, content):
    store = make_store()
    publish(NEW, content)

    result = store.refresh()

    assert (result, store.snapshot.bundle.built_at, cached.exists()) == (False, CURRENT, False)


@pytest.mark.parametrize("body", ["[]", "{}", "null", "<html>"])
def test_survives_an_unusable_manifest(make_store, httpx_mock, body):
    store = make_store()
    httpx_mock.add_response(url=f"{URL}/manifest.json", text=body)

    result = store.refresh()

    assert (result, store.snapshot.bundle.built_at) == (False, CURRENT)


def test_survives_being_offline(make_store, httpx_mock):
    store = make_store()
    httpx_mock.add_exception(httpx.ConnectError("offline"))

    result = store.refresh()

    assert (result, store.snapshot.bundle.built_at) == (False, CURRENT)


@pytest.mark.parametrize(
    ("content", "origin"),
    [(serialise(NEW), "update"), (serialise(OLD), "package"), (b"broken", "package")],
)
def test_starts_with_the_newest_usable_copy(make_store, cached, content, origin):
    cached.parent.mkdir()
    cached.write_bytes(content)

    result = make_store().snapshot

    assert result.origin == origin


def test_parallel_writes_do_not_collide(cached):
    failures = []

    def write():
        try:
            for _ in range(50):
                store_module._write_atomically(cached, b"content")
        except OSError as exc:
            failures.append(exc)

    threads = [threading.Thread(target=write) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()  # act

    assert (failures, [file.name for file in cached.parent.iterdir()]) == ([], [cached.name])


def test_updates_run_in_the_background_until_stopped(monkeypatch):
    monkeypatch.delenv(store_module.DISABLE_UPDATES_ENV, raising=False)
    calls = threading.Semaphore(0)

    class FakeStore:
        def refresh(self):
            calls.release()

    stop = start_updates(FakeStore(), interval=0.001)

    result = [calls.acquire(timeout=5) for _ in range(3)]

    stop.set()
    assert result == [True, True, True]


def test_updates_can_be_disabled(monkeypatch):
    monkeypatch.setenv(store_module.DISABLE_UPDATES_ENV, "1")

    result = start_updates(None)

    assert result is None
