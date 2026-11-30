"""Tests for the temporary AC-13 negative proof classifier (Issue #10).

All identifiers are fictitious and no network call is made: HTTP is a fake.
"""

import base64
import importlib.util
import json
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


def test_identifiers_are_masked_in_both_cases_before_any_result():
    _, lines, _ = execute()

    masks = {line.removeprefix("::add-mask::") for line in lines[:-1]}
    expected = {OWNER_ID, REPOSITORY_ID}
    expected |= {v for i in (CLIENT_ID, TENANT_ID) for v in (i, i.upper())}
    assert masks == expected
    assert lines[-1].startswith("RESULT=")
    assert GITHUB_TOKEN not in masks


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
