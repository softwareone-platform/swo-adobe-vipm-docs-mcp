import json
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from vipmp_docs_mcp.codegen import LANGUAGES, environment_variables, generate

PATH = "/v3/customers/{customer-id}/orders"
BODY = {"text": 'O\'Brien "Q" $HOME `id` é\nJSON', "yes": True, "none": None, "list": [{"n": 1.5}]}


@pytest.fixture
def server():
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            received.append((self.path, dict(self.headers), json.loads(self.rfile.read(length))))
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *arguments):
            pass

    listener = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=listener.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{listener.server_port}", received
    listener.shutdown()
    listener.server_close()


@pytest.mark.parametrize(
    ("language", "command"),
    [("curl", ["bash", "-c"]), ("python", ["python", "-c"])],
)
def test_generated_code_sends_the_request(server, monkeypatch, language, command):
    url, received = server
    program = shutil.which(command[0])
    for name, value in {
        "VIPMP_BASE_URL": url,
        "VIPMP_API_KEY": "key",
        "VIPMP_ACCESS_TOKEN": "token",
        "CUSTOMER_ID": "42",
    }.items():
        monkeypatch.setenv(name, value)
    code = generate(language, "POST", PATH, BODY)

    subprocess.run([program, *command[1:], code], check=True, capture_output=True, timeout=20)

    path, headers, body = received[0]
    lowered = {name.lower(): value for name, value in headers.items()}
    assert (path, body) == ("/v3/customers/42/orders", BODY)
    assert lowered["authorization"] == "Bearer token"
    assert lowered["x-api-key"] == "key"
    assert lowered["x-request-id"]
    assert lowered["x-correlation-id"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_requests_without_a_body_send_none(language):
    result = generate(language, "GET", PATH, None)

    assert "body" not in result.replace("--data", "body").lower()


def test_lists_the_variables_to_set():
    result = environment_variables(PATH)

    assert result == ["VIPMP_BASE_URL", "VIPMP_API_KEY", "VIPMP_ACCESS_TOKEN", "CUSTOMER_ID"]


@pytest.mark.parametrize("path", ['/v3/"; id; "', "/v3/$(id)", "/v3/`id`", "/v3/a b", "/v3/a\nb"])
@pytest.mark.parametrize("language", LANGUAGES)
def test_rejects_paths_that_could_inject_code(language, path):
    with pytest.raises(ValueError, match="not valid"):
        generate(language, "GET", path, None)
