"""Tests for the temporary AC-13 negative proof classifier (Issue #10).

All identifiers are fictitious. The classifier tests use a fake HTTP transport,
and an autouse fixture refuses any socket connection that is not loopback, so
no test can reach GitHub, Entra or any other external host. Only the transport
tests talk to a local server on 127.0.0.1.
"""

import base64
import http.server
import importlib.util
import json
import socket
import threading
import urllib.parse
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/oidc_negative_proof.py"
_spec = importlib.util.spec_from_file_location("oidc_negative_proof", SCRIPT)
proof = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(proof)

CLIENT_ID = "00000000-0000-4000-8000-0000000000aa"
TENANT_ID = "00000000-0000-4000-8000-0000000000bb"
OWNER_ID = "1111111"
REPOSITORY_ID = "222222222"
REQUEST_TOKEN = "fake-actions-request-token"
SUBJECT = f"repo:octo-owner@{OWNER_ID}/CostOps@{REPOSITORY_ID}:ref:refs/heads/main"
SENTINEL = "RAW-ENTRA-DESCRIPTION-MUST-NOT-LEAK"


def jwt(**overrides):
    claims = {"iss": proof.ISSUER, "aud": proof.AUDIENCE, "sub": SUBJECT} | overrides
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=")
    return f"eyJhbGciOiJSUzI1NiJ9.{payload.decode()}.fake-signature"


GITHUB_TOKEN = jwt()


def entra_error(*codes, status=400):
    body = {"error": "invalid_client", "error_description": SENTINEL}
    body["error_codes"] = list(codes)
    return status, json.dumps(body).encode()


def environment(**overrides):
    env = {
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REPOSITORY": "octo-owner/CostOps",
        "GITHUB_REPOSITORY_OWNER": "octo-owner",
        "GITHUB_REPOSITORY_OWNER_ID": OWNER_ID,
        "GITHUB_REPOSITORY_ID": REPOSITORY_ID,
        "ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.example.test/oidc?api=1",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN": REQUEST_TOKEN,
        "OIDC_NEG_CLIENT_ID": CLIENT_ID,
        "OIDC_NEG_TENANT_ID": TENANT_ID,
    }
    env.update(overrides)
    return {key: value for key, value in env.items() if value is not None}


class FakeHttp:
    def __init__(self, entra=None, github=None):
        self.github = github or (200, json.dumps({"value": GITHUB_TOKEN}).encode())
        self.entra = entra or entra_error(proof.SUBJECT_REJECTED)
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        response = self.github if method == "GET" else self.entra
        if isinstance(response, BaseException):
            raise response
        return response


def execute(env=None, http=None):
    lines = []
    http = http or FakeHttp()
    code = proof.main(env or environment(), http, lines.append)
    return code, lines, http


def result_line(lines):
    (line,) = [line for line in lines if not line.startswith("::add-mask::")]
    return line


def test_pass_only_on_exact_subject_rejection():
    code, lines, _ = execute()

    assert code == 0
    assert result_line(lines) == "RESULT=PASS reason=subject-rejected code=AADSTS700213"


def test_fail_when_entra_issues_a_token():
    issued = (200, json.dumps({"access_token": "AZURE-ACCESS-TOKEN"}).encode())

    code, lines, _ = execute(http=FakeHttp(entra=issued))

    assert code == 1
    assert result_line(lines) == "RESULT=FAIL reason=token-issued"
    assert not any("AZURE-ACCESS-TOKEN" in line for line in lines)


def test_fail_even_if_token_arrives_with_a_redirect_status():
    issued = (302, json.dumps({"access_token": "x"}).encode())

    code, lines, _ = execute(http=FakeHttp(entra=issued))

    assert (code, result_line(lines)) == (1, "RESULT=FAIL reason=token-issued")


def test_fail_even_if_token_arrives_with_an_error_status():
    issued = (400, json.dumps({"access_token": "x", "error_codes": [700213]}).encode())

    code, lines, _ = execute(http=FakeHttp(entra=issued))

    assert (code, result_line(lines)) == (1, "RESULT=FAIL reason=token-issued")


@pytest.mark.parametrize(
    ("env_overrides", "http", "expected"),
    [
        ({"OIDC_NEG_CLIENT_ID": None}, None, "reason=identifiers-missing"),
        ({"OIDC_NEG_TENANT_ID": ""}, None, "reason=identifiers-missing"),
        ({"OIDC_NEG_CLIENT_ID": "not-a-guid"}, None, "reason=identifiers-malformed"),
        ({"GITHUB_REF": "refs/heads/feature"}, None, "reason=ref-not-main"),
        ({"GITHUB_REPOSITORY_ID": None}, None, "reason=github-context-missing"),
        (
            {"ACTIONS_ID_TOKEN_REQUEST_URL": None},
            None,
            "reason=github-oidc-unavailable",
        ),
        ({}, FakeHttp(github=(500, b"oops")), "reason=github-oidc-unavailable"),
        ({}, FakeHttp(github=(302, b"")), "reason=github-redirect-refused"),
        ({}, FakeHttp(github=(307, b"{}")), "reason=github-redirect-refused"),
        ({}, FakeHttp(github=(200, b"{}")), "reason=github-oidc-unavailable"),
        ({}, FakeHttp(github=OSError("down")), "reason=github-network-error"),
        (
            {},
            FakeHttp(github=(200, json.dumps({"value": "a.b"}).encode())),
            "reason=github-token-unparseable",
        ),
    ],
)
def test_inconclusive_before_reaching_entra(env_overrides, http, expected):
    http = http or FakeHttp()

    code, lines, http = execute(environment(**env_overrides), http)

    assert code == 2
    assert result_line(lines) == f"RESULT=INCONCLUSIVE {expected}"
    assert [call for call in http.calls if call[0] == "POST"] == []


@pytest.mark.parametrize(
    ("claims", "expected"),
    [
        ({"iss": "https://issuer.example.test"}, "issuer-unexpected"),
        ({"aud": "api://other"}, "audience-unexpected"),
        ({"aud": [proof.AUDIENCE, "api://other"]}, "audience-unexpected"),
        (
            {"sub": SUBJECT.replace(":ref:refs/heads/main", ":environment:collect")},
            "subject-has-environment",
        ),
        (
            {"sub": SUBJECT.replace("refs/heads/main", "refs/heads/other")},
            "subject-unexpected",
        ),
        ({"sub": SUBJECT.replace("octo-owner", "Octo-Owner")}, "subject-unexpected"),
    ],
)
def test_inconclusive_on_unexpected_github_claims(claims, expected):
    github = (200, json.dumps({"value": jwt(**claims)}).encode())

    code, lines, http = execute(http=FakeHttp(github=github))

    assert code == 2
    assert result_line(lines) == f"RESULT=INCONCLUSIVE reason={expected}"
    assert [call for call in http.calls if call[0] == "POST"] == []


@pytest.mark.parametrize(
    ("entra", "expected"),
    [
        (entra_error(700016), "reason=identifier-rejected code=AADSTS700016"),
        (entra_error(90002), "reason=identifier-rejected code=AADSTS90002"),
        (entra_error(900023), "reason=identifier-rejected code=AADSTS900023"),
        (entra_error(70021), "reason=entra-error-other code=AADSTS70021"),
        (entra_error(700211), "reason=entra-error-other code=AADSTS700211"),
        (entra_error(700212), "reason=entra-error-other code=AADSTS700212"),
        (entra_error(700213, 50012), "reason=entra-codes-ambiguous code=AADSTS700213"),
        (
            entra_error(700213, status=500),
            "reason=entra-codes-ambiguous code=AADSTS700213",
        ),
        (entra_error(), "reason=entra-error-without-code"),
        (entra_error(True), "reason=entra-error-without-code"),
        ((200, b"{}"), "reason=entra-unexpected-success"),
        ((400, b"<html>bad gateway</html>"), "reason=entra-response-unparseable"),
        ((400, b"[700213]"), "reason=entra-response-unparseable"),
        (OSError("timeout"), "reason=entra-network-error"),
        ((302, b""), "reason=entra-redirect-refused"),
        ((308, b"<html>moved</html>"), "reason=entra-redirect-refused"),
        (entra_error(700213, status=301), "reason=entra-redirect-refused"),
    ],
)
def test_inconclusive_on_ambiguous_entra_outcomes(entra, expected):
    code, lines, _ = execute(http=FakeHttp(entra=entra))

    assert code == 2
    assert result_line(lines) == f"RESULT=INCONCLUSIVE {expected}"


def test_unexpected_exception_never_prints_its_message():
    def exploding_http(method, url, headers, body):
        raise RuntimeError(f"failure talking to {url} for {TENANT_ID}")

    code, lines, _ = execute(http=exploding_http)

    assert code == 2
    assert (
        result_line(lines) == "RESULT=INCONCLUSIVE reason=internal-error-RuntimeError"
    )


@pytest.mark.parametrize(
    "entra",
    [
        entra_error(proof.SUBJECT_REJECTED),
        entra_error(700016),
        (200, json.dumps({"access_token": "AZURE-ACCESS-TOKEN"}).encode()),
        (400, SENTINEL.encode()),
    ],
)
def test_output_holds_no_identifier_token_or_raw_response(entra):
    _, lines, _ = execute(http=FakeHttp(entra=entra))

    printed = "\n".join(line for line in lines if not line.startswith("::add-mask::"))
    secrets = [CLIENT_ID, TENANT_ID, OWNER_ID, REPOSITORY_ID, REQUEST_TOKEN]
    secrets += [GITHUB_TOKEN, SUBJECT, SENTINEL, "AZURE-ACCESS-TOKEN"]
    for value in secrets:
        assert value.lower() not in printed.lower()


def test_identifiers_and_tokens_are_masked_before_any_result():
    _, lines, _ = execute()

    masks = {line.removeprefix("::add-mask::") for line in lines[:-1]}
    expected = {OWNER_ID, REPOSITORY_ID, REQUEST_TOKEN, GITHUB_TOKEN}
    expected |= {v for i in (CLIENT_ID, TENANT_ID) for v in (i, i.upper())}
    assert masks == expected
    assert all(line.startswith("::add-mask::") for line in lines[:-1])
    assert lines[-1].startswith("RESULT=")


def test_each_token_is_masked_before_it_is_used():
    timeline = []
    fake = FakeHttp()

    def http(method, url, headers, body):
        timeline.append(("http", method))
        return fake(method, url, headers, body)

    proof.main(environment(), http, lambda line: timeline.append(("out", line)))

    def position(event):
        return timeline.index(event)

    bearer_mask = ("out", f"::add-mask::{REQUEST_TOKEN}")
    jwt_mask = ("out", f"::add-mask::{GITHUB_TOKEN}")
    assert position(bearer_mask) < position(("http", "GET"))
    assert position(("http", "GET")) < position(jwt_mask) < position(("http", "POST"))


def test_retrieved_token_is_masked_even_when_unparseable():
    github = (200, json.dumps({"value": "not.a-jwt"}).encode())

    _, lines, _ = execute(http=FakeHttp(github=github))

    assert "::add-mask::not.a-jwt" in lines
    assert result_line(lines) == "RESULT=INCONCLUSIVE reason=github-token-unparseable"


def test_requests_have_the_expected_shape():
    _, _, http = execute()

    (get, post) = http.calls
    assert get[0] == "GET"
    assert get[1].startswith("https://token.example.test/oidc?api=1&audience=")
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(get[1]).query)["audience"] == [
        proof.AUDIENCE
    ]
    assert get[2]["Authorization"] == f"bearer {REQUEST_TOKEN}"
    assert post[0] == "POST"
    assert post[1] == f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
    form = urllib.parse.parse_qs(post[3].decode())
    assert form == {
        "client_id": [CLIENT_ID],
        "scope": ["https://management.azure.com/.default"],
        "grant_type": ["client_credentials"],
        "client_assertion_type": [proof.JWT_BEARER],
        "client_assertion": [GITHUB_TOKEN],
    }


def test_step_summary_gets_only_the_result_line(tmp_path):
    summary = tmp_path / "summary.md"

    execute(environment(GITHUB_STEP_SUMMARY=str(summary)))

    assert summary.read_text(encoding="utf-8") == (
        "`RESULT=PASS reason=subject-rejected code=AADSTS700213`\n"
    )


@pytest.mark.parametrize(
    ("verdict", "exit_code"), [("PASS", 0), ("FAIL", 1), ("INCONCLUSIVE", 2)]
)
def test_exit_codes(verdict, exit_code):
    assert proof.Result(verdict, "x").exit_code == exit_code


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def no_external_network(monkeypatch):
    real_connect = socket.socket.connect

    def loopback_only(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if host not in LOOPBACK:
            raise RuntimeError(f"external network disabled in tests: {host}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", loopback_only)


def test_external_connections_are_refused():
    with pytest.raises(RuntimeError, match="external network disabled"):
        socket.create_connection(("192.0.2.1", 443), timeout=1)


@pytest.fixture
def local_server():
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def respond(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            hits.append((self.command, self.path, self.headers.get("Authorization")))
            if self.path.startswith("/oidc"):
                body = json.dumps({"value": GITHUB_TOKEN}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path.startswith("/redirect"):
                self.send_response(int(self.path.split("/")[2]))
                self.send_header("Location", f"http://127.0.0.1:{port}/target")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = json.dumps({"error_codes": [700213]}).encode()
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = respond

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}", hits
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_transport_refuses_redirects(local_server, method, status):
    base, hits = local_server
    headers = {"Authorization": "bearer must-not-follow"}
    body = b"x=1" if method == "POST" else None

    code, _ = proof.urllib_http(method, f"{base}/redirect/{status}", headers, body)

    assert code == status
    assert [path for _, path, _ in hits] == [f"/redirect/{status}"]


def test_transport_returns_error_status_and_body(local_server):
    base, _ = local_server

    status, body = proof.urllib_http("POST", f"{base}/token", {}, b"x=1")

    assert (status, json.loads(body)) == (400, {"error_codes": [700213]})


def test_transport_uses_a_bounded_timeout(monkeypatch):
    seen = {}

    def fake_open(request, timeout):
        seen["timeout"] = timeout
        raise TimeoutError

    monkeypatch.setattr(proof.OPENER, "open", fake_open)

    with pytest.raises(TimeoutError):
        proof.urllib_http("GET", "https://example.test", {}, None)
    assert seen["timeout"] == proof.TIMEOUT_SECONDS == 15


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_end_to_end_github_redirect_is_inconclusive_and_not_followed(
    local_server, status
):
    base, hits = local_server
    env = environment(ACTIONS_ID_TOKEN_REQUEST_URL=f"{base}/redirect/{status}/oidc?x=1")
    lines = []

    code = proof.main(env, proof.urllib_http, lines.append)

    assert code == 2
    assert result_line(lines) == "RESULT=INCONCLUSIVE reason=github-redirect-refused"
    assert [path for _, path, _ in hits if path.startswith("/target")] == []
    assert len(hits) == 1


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_end_to_end_entra_redirect_is_inconclusive_and_not_followed(
    local_server, monkeypatch, status
):
    base, hits = local_server
    monkeypatch.setattr(
        proof, "ENTRA_TOKEN_URL", f"{base}/redirect/{status}/{{tenant}}"
    )
    env = environment(ACTIONS_ID_TOKEN_REQUEST_URL=f"{base}/oidc?x=1")
    lines = []

    code = proof.main(env, proof.urllib_http, lines.append)

    assert code == 2
    assert result_line(lines) == "RESULT=INCONCLUSIVE reason=entra-redirect-refused"
    assert [method for method, _, _ in hits] == ["GET", "POST"]
    assert [path for _, path, _ in hits if path.startswith("/target")] == []
    printed = "\n".join(line for line in lines if not line.startswith("::add-mask::"))
    for value in (CLIENT_ID, TENANT_ID, REQUEST_TOKEN, GITHUB_TOKEN):
        assert value not in printed
