"""Temporary AC-13 negative proof (Issue #10): token request without `collect`.

Run by .github/workflows/oidc-negative-proof.yml in a job that has NO
Environment. It requests a GitHub OIDC token, checks that the token carries the
expected issuer, audience and branch subject, and presents it to Microsoft
Entra for the lab identity. The federated credential trusts only
`...:environment:collect`, so Entra must refuse the subject.

Verdicts:
  PASS          Entra answered with exactly AADSTS700213 (subject mismatch),
                which needs a resolved tenant and identity, so the identifiers
                were valid and only the subject was refused.
  FAIL          Entra issued an access token: AC-13 violated. The token is
                dropped unused.
  INCONCLUSIVE  anything else (missing or wrong identifiers, unexpected
                claims, other or ambiguous Entra codes, network errors).

Output is one line, `RESULT=<verdict> reason=<slug> [code=AADSTS<n>]`, preceded
only by ::add-mask:: commands that the runner consumes: the identifiers (lower
and upper case), the GitHub numeric IDs, the OIDC request bearer token (before
it is used) and the retrieved OIDC JWT (as soon as it arrives). Tokens, HTTP
bodies, identifiers and exception messages are never printed otherwise and
never written to disk. HTTP redirects are never followed: a 3xx answer is
INCONCLUSIVE. Exit codes: 0 PASS, 1 FAIL, 2 INCONCLUSIVE. Standard library only.
"""

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass

ISSUER = "https://token.actions.githubusercontent.com"
AUDIENCE = "api://AzureADTokenExchange"
ENTRA_TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
ARM_SCOPE = "https://management.azure.com/.default"
JWT_BEARER = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
MAIN_REF = "refs/heads/main"
SUBJECT_REJECTED = 700213
IDENTIFIER_REJECTED = frozenset({700016, 90002, 900023})
TIMEOUT_SECONDS = 15
GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)

# (method, url, headers, body) -> (status, body). Raises OSError on network errors.
Http = Callable[[str, str, Mapping[str, str], bytes | None], tuple[int, bytes]]


@dataclass(frozen=True)
class Result:
    verdict: str
    reason: str
    code: int | None = None

    @property
    def exit_code(self) -> int:
        return {"PASS": 0, "FAIL": 1}.get(self.verdict, 2)

    def line(self) -> str:
        code = f" code=AADSTS{self.code}" if self.code is not None else ""
        return f"RESULT={self.verdict} reason={self.reason}{code}"


def inconclusive(reason: str, code: int | None = None) -> Result:
    return Result("INCONCLUSIVE", reason, code)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect: urllib would forward Authorization to the target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # the 3xx then surfaces as HTTPError and is classified


OPENER = urllib.request.build_opener(NoRedirect)


def urllib_http(
    method: str, url: str, headers: Mapping[str, str], body: bytes | None
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=dict(headers))
    request.method = method
    try:
        with OPENER.open(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        try:
            return error.code, error.read()
        finally:
            error.close()


def mask_command(value: str) -> str:
    return f"::add-mask::{value}"


def mask_commands(values: list[str]) -> list[str]:
    variants = set()
    for value in filter(None, values):
        variants |= {value, value.lower(), value.upper()}
    return [mask_command(value) for value in sorted(variants)]


def expected_subject(env: Mapping[str, str]) -> str | None:
    owner = env.get("GITHUB_REPOSITORY_OWNER", "")
    owner_id = env.get("GITHUB_REPOSITORY_OWNER_ID", "")
    repository = env.get("GITHUB_REPOSITORY", "")
    repository_id = env.get("GITHUB_REPOSITORY_ID", "")
    _, _, name = repository.partition("/")
    if not (owner and owner_id and name and repository_id):
        return None
    return f"repo:{owner}@{owner_id}/{name}@{repository_id}:ref:{MAIN_REF}"


def decode_claims(jwt: str) -> dict:
    parts = jwt.split(".")
    if len(parts) != 3:
        raise ValueError("not a JWT")
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    claims = json.loads(base64.urlsafe_b64decode(payload))
    if not isinstance(claims, dict):
        raise ValueError("claims are not an object")
    return claims


def check_claims(claims: Mapping[str, object], subject: str) -> Result | None:
    if claims.get("iss") != ISSUER:
        return inconclusive("issuer-unexpected")
    audience = claims.get("aud")
    if (audience if isinstance(audience, list) else [audience]) != [AUDIENCE]:
        return inconclusive("audience-unexpected")
    actual = claims.get("sub")
    if not isinstance(actual, str):
        return inconclusive("subject-unexpected")
    if ":environment:" in actual:
        return inconclusive("subject-has-environment")
    if actual != subject:
        return inconclusive("subject-unexpected")
    return None


def classify_entra(status: int, body: bytes) -> Result:
    try:
        payload = json.loads(body)
    except ValueError:
        payload = None
    if isinstance(payload, dict) and "access_token" in payload:
        return Result("FAIL", "token-issued")
    if is_redirect(status):
        return inconclusive("entra-redirect-refused")
    if not isinstance(payload, dict):
        return inconclusive("entra-response-unparseable")
    if status < 400:
        return inconclusive("entra-unexpected-success")
    codes = payload.get("error_codes")
    if not (isinstance(codes, list) and codes and all(type(c) is int for c in codes)):
        return inconclusive("entra-error-without-code")
    if codes == [SUBJECT_REJECTED] and status in (400, 401):
        return Result("PASS", "subject-rejected", SUBJECT_REJECTED)
    if SUBJECT_REJECTED in codes:
        return inconclusive("entra-codes-ambiguous", SUBJECT_REJECTED)
    for code in codes:
        if code in IDENTIFIER_REJECTED:
            return inconclusive("identifier-rejected", code)
    return inconclusive("entra-error-other", codes[0])


def is_redirect(status: int) -> bool:
    return 300 <= status < 400


def github_token(env: Mapping[str, str], http: Http) -> str | Result:
    url = env.get("ACTIONS_ID_TOKEN_REQUEST_URL", "")
    bearer = env.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "")
    if not (url and bearer):
        return inconclusive("github-oidc-unavailable")
    separator = "&" if "?" in url else "?"
    audience = urllib.parse.quote(AUDIENCE, safe="")
    headers = {"Authorization": f"bearer {bearer}", "Accept": "application/json"}
    status, body = http("GET", f"{url}{separator}audience={audience}", headers, None)
    if is_redirect(status):
        return inconclusive("github-redirect-refused")
    if status != 200:
        return inconclusive("github-oidc-unavailable")
    try:
        payload = json.loads(body)
    except ValueError:
        return inconclusive("github-oidc-unavailable")
    value = payload.get("value") if isinstance(payload, dict) else None
    if not isinstance(value, str) or not value:
        return inconclusive("github-oidc-unavailable")
    return value


def run(env: Mapping[str, str], http: Http, emit: Callable[[str], None]) -> Result:
    client_id = env.get("OIDC_NEG_CLIENT_ID", "").strip()
    tenant_id = env.get("OIDC_NEG_TENANT_ID", "").strip()
    owner_id = env.get("GITHUB_REPOSITORY_OWNER_ID", "")
    repository_id = env.get("GITHUB_REPOSITORY_ID", "")
    for command in mask_commands([client_id, tenant_id, owner_id, repository_id]):
        emit(command)
    bearer = env.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "")
    if bearer:
        emit(mask_command(bearer))

    if env.get("GITHUB_REF") != MAIN_REF:
        return inconclusive("ref-not-main")
    if not (client_id and tenant_id):
        return inconclusive("identifiers-missing")
    if not (GUID.fullmatch(client_id) and GUID.fullmatch(tenant_id)):
        return inconclusive("identifiers-malformed")
    subject = expected_subject(env)
    if subject is None:
        return inconclusive("github-context-missing")

    try:
        token = github_token(env, http)
    except OSError:
        return inconclusive("github-network-error")
    if isinstance(token, Result):
        return token
    emit(mask_command(token))
    try:
        claims = decode_claims(token)
    except ValueError:
        return inconclusive("github-token-unparseable")
    mismatch = check_claims(claims, subject)
    if mismatch is not None:
        return mismatch

    form = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "scope": ARM_SCOPE,
            "grant_type": "client_credentials",
            "client_assertion_type": JWT_BEARER,
            "client_assertion": token,
        }
    ).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    try:
        status, body = http(
            "POST", ENTRA_TOKEN_URL.format(tenant=tenant_id), headers, form
        )
    except OSError:
        return inconclusive("entra-network-error")
    return classify_entra(status, body)


def main(
    env: Mapping[str, str] | None = None,
    http: Http = urllib_http,
    emit: Callable[[str], None] = print,
) -> int:
    env = os.environ if env is None else env
    try:
        result = run(env, http, emit)
    except Exception as error:  # never print messages: they may hold identifiers
        result = inconclusive(f"internal-error-{type(error).__name__}")
    emit(result.line())
    summary = env.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"`{result.line()}`\n")
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
