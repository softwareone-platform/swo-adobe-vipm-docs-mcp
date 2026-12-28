from __future__ import annotations

import json
import pprint
import re
from collections.abc import Callable
from typing import Any

_PARAMETER = re.compile(r"\{([\w-]+)\}")
_SAFE_PATH = re.compile(r"[\w\-./{}]+(\?[\w\-./=&,%]*)?")


def generate(language: str, method: str, path: str, body: dict[str, Any] | None) -> str:
    """Write a request in one of the supported languages.

    The result reads the base URL, API key, access token and any path parameters from
    environment variables, so it runs once those are set.

    Args:
        language: A key of ``LANGUAGES``.
        method: HTTP method.
        path: API path; ``{parameters}`` become environment variables.
        body: Request body, or None to send none.

    Raises:
        ValueError: If the path contains characters that don't belong in one.
    """
    if not _SAFE_PATH.fullmatch(path):
        raise ValueError(f"`{path}` contains characters that are not valid in a path.")
    return LANGUAGES[language](method, "/" + path.lstrip("/"), body)


def environment_variables(path: str) -> list[str]:
    """List the environment variables a generated request reads."""
    names = ["VIPMP_BASE_URL", "VIPMP_API_KEY", "VIPMP_ACCESS_TOKEN"]
    return names + [_variable(name) for name in _PARAMETER.findall(path)]


def _variable(parameter: str) -> str:
    return parameter.replace("-", "_").upper()


def _curl(method: str, path: str, body: dict[str, Any] | None) -> str:
    path = _PARAMETER.sub(lambda match: f"${{{_variable(match.group(1))}}}", path)
    lines = [
        f'curl -X {method} "${{VIPMP_BASE_URL}}{path}"',
        '  -H "Authorization: Bearer ${VIPMP_ACCESS_TOKEN}"',
        '  -H "X-Api-Key: ${VIPMP_API_KEY}"',
        '  -H "X-Request-Id: $(date +%s)-${RANDOM}"',
        '  -H "X-Correlation-Id: $(date +%s)-${RANDOM}"',
        '  -H "Accept: application/json"',
    ]
    if body is None:
        return " \\\n".join(lines)
    lines += ['  -H "Content-Type: application/json"', "  --data-binary @- <<'JSON'"]
    return " \\\n".join(lines) + f"\n{format_json(body)}\nJSON"


def _powershell(method: str, path: str, body: dict[str, Any] | None) -> str:
    path = _PARAMETER.sub(lambda match: f"$($env:{_variable(match.group(1))})", path)
    lines = [
        "$headers = @{",
        '    "Authorization"    = "Bearer $($env:VIPMP_ACCESS_TOKEN)"',
        '    "X-Api-Key"        = $env:VIPMP_API_KEY',
        '    "X-Request-Id"     = [guid]::NewGuid().ToString()',
        '    "X-Correlation-Id" = [guid]::NewGuid().ToString()',
        '    "Accept"           = "application/json"',
        "}",
    ]
    request = f'Invoke-RestMethod -Method {method} -Uri "$($env:VIPMP_BASE_URL){path}"'
    if body is None:
        return "\n".join([*lines, f"{request} -Headers $headers"])
    return "\n".join(
        [
            *lines,
            "$body = @'",
            format_json(body),
            "'@",
            f"{request} -Headers $headers `",
            '    -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($body))',
        ]
    )


def _python(method: str, path: str, body: dict[str, Any] | None) -> str:
    path = _PARAMETER.sub(lambda match: f"{{os.environ['{_variable(match.group(1))}']}}", path)
    lines = [
        "import os",
        "import uuid",
        "",
        "import httpx",
        "",
        "headers = {",
        '    "Authorization": f"Bearer {os.environ[\'VIPMP_ACCESS_TOKEN\']}",',
        '    "X-Api-Key": os.environ["VIPMP_API_KEY"],',
        '    "X-Request-Id": str(uuid.uuid4()),',
        '    "X-Correlation-Id": str(uuid.uuid4()),',
        '    "Accept": "application/json",',
        "}",
    ]
    argument = ""
    if body is not None:
        lines.append(f"body = {pprint.pformat(body, sort_dicts=False, width=88)}")
        argument = ", json=body"
    return "\n".join(
        [
            *lines,
            "",
            "response = httpx.request(",
            f'    "{method}",',
            f"    f\"{{os.environ['VIPMP_BASE_URL']}}{path}\",",
            f"    headers=headers{argument},",
            "    timeout=30,",
            ")",
            "response.raise_for_status()",
            "print(response.json())",
        ]
    )


def _csharp(method: str, path: str, body: dict[str, Any] | None) -> str:
    path = _PARAMETER.sub(lambda match: f'{{Env("{_variable(match.group(1))}")}}', path)
    lines = [
        "using System.Net.Http.Headers;",
        "using System.Text;",
        "",
        "static string Env(string name) => Environment.GetEnvironmentVariable(name)",
        '    ?? throw new InvalidOperationException($"Set {name} first.");',
        "",
        "using var client = new HttpClient();",
        f"using var request = new HttpRequestMessage(HttpMethod.{method.capitalize()},",
        f'    $"{{Env("VIPMP_BASE_URL")}}{path}");',
        "request.Headers.Authorization =",
        '    new AuthenticationHeaderValue("Bearer", Env("VIPMP_ACCESS_TOKEN"));',
        'request.Headers.Add("X-Api-Key", Env("VIPMP_API_KEY"));',
        'request.Headers.Add("X-Request-Id", Guid.NewGuid().ToString());',
        'request.Headers.Add("X-Correlation-Id", Guid.NewGuid().ToString());',
        'request.Headers.Add("Accept", "application/json");',
    ]
    if body is not None:
        # A raw string literal ends at the first run of three quotes, which JSON never has.
        lines += [
            'request.Content = new StringContent("""',
            format_json(body),
            '""", Encoding.UTF8, "application/json");',
        ]
    return "\n".join(
        [
            *lines,
            "",
            "using var response = await client.SendAsync(request);",
            "response.EnsureSuccessStatusCode();",
            "Console.WriteLine(await response.Content.ReadAsStringAsync());",
        ]
    )


def format_json(body: dict[str, Any]) -> str:
    """Format a body for reading, leaving non-ASCII text as it is."""
    return json.dumps(body, ensure_ascii=False, indent=2)


LANGUAGES: dict[str, Callable[[str, str, dict[str, Any] | None], str]] = {
    "curl": _curl,
    "powershell": _powershell,
    "python": _python,
    "csharp": _csharp,
}
