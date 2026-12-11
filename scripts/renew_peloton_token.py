"""Renew Peloton OAuth credentials without logging or publishing their values.

Run only from trusted main-branch jobs in the peloton-authentication environment.
Environment secrets are loaded after the shared job concurrency lock is acquired.
"""
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

REPOSITORY = "ericguitard/guitard-peloton"
ENVIRONMENT = "peloton-authentication"
TOKEN_URL = "https://auth.onepeloton.com/oauth/token"
PROFILE_URL = "https://api.onepeloton.com/api/me"


class RenewalError(Exception):
    """Safe diagnostic containing no upstream response or credential."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, *, data=None, token=None):
    headers = {
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (personal workout report)",
        "Peloton-Platform": "web",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 401 and url == PROFILE_URL:
            return None
        raise RenewalError("Peloton rejected the authentication request; reauthentication may be required.") from None
    except (OSError, ValueError):
        raise RenewalError("Peloton authentication service was unavailable or returned an invalid response.") from None


def token_expiry_hint(token):
    # An unverified expiry is only a scheduling hint, never proof of authentication.
    try:
        part = token.split(".")[1]
        value = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        expiry = value.get("exp")
        return expiry if isinstance(expiry, (int, float)) else 0
    except (ValueError, IndexError, TypeError):
        return 0


def validate_token(value):
    if not isinstance(value, str) or not value or len(value) > 30000 or any(c.isspace() for c in value):
        raise RenewalError("Peloton returned an invalid credential format.")
    return value


def mask(value):
    # Credential format disallows newlines, avoiding workflow-command injection.
    print("::add-mask::" + validate_token(value), flush=True)


def persist_secret(name, value, *, environment=True):
    command = ["gh", "secret", "set", name, "--repo", REPOSITORY]
    if environment:
        command += ["--env", ENVIRONMENT]
    # gh encrypts against GitHub's public key. Plaintext is passed on stdin only.
    for attempt in range(3):
        result = subprocess.run(command, input=value, text=True, capture_output=True, check=False)
        if result.returncode == 0:
            return
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise RenewalError("Cannot save rotated authentication credentials. Check the secret-writer permissions; secure reauthentication may be required. Do not retry an old rotating refresh token.")


def export_token(value):
    target = os.environ.get("GITHUB_ENV")
    if not target:
        raise RenewalError("This command requires the trusted GitHub Actions environment.")
    with open(target, "a", encoding="utf-8") as output:
        output.write("PELOTON_" + "TOKEN=" + validate_token(value) + "\n")


def renew(*, force=False):
    # Match the existing collector's accepted secret format.
    access = os.environ.get("PELOTON_TOKEN", "").removeprefix("Bearer ").strip()
    refresh = os.environ.get("PELOTON_REFRESH_TOKEN", "")
    client = os.environ.get("PELOTON_CLIENT_ID", "")
    writer = os.environ.get("GH_TOKEN", "")
    if not refresh or not client or not writer:
        if access and not force:
            # The existing collector validates /api/me before fetching workouts.
            # Optional, unconfigured renewal must not replace that established path.
            print("::warning::Automatic renewal is not configured. Add the refresh credential, matching client ID and secret-writer credential to the protected environment.")
            export_token(access)
            return "setup_required"
        raise RenewalError("Automatic renewal requires PELOTON_REFRESH_TOKEN, PELOTON_CLIENT_ID and PELOTON_SECRET_WRITE_TOKEN in the protected environment.")
    profile = request_json(PROFILE_URL, token=access) if access else None
    healthy = isinstance(profile, dict) and bool(profile.get("id"))
    if healthy and not force and token_expiry_hint(access) > time.time() + 7 * 86400:
        export_token(access)
        print("Peloton authentication is valid; renewal is not due.")
        return "valid"
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,200}", client):
        raise RenewalError("PELOTON_CLIENT_ID must match the OAuth client that issued the refresh credential.")
    validate_token(refresh)
    payload = urllib.parse.urlencode({"grant_type": "refresh_token", "client_id": client, "refresh_token": refresh}).encode()
    tokens = request_json(TOKEN_URL, data=payload)
    if not isinstance(tokens, dict):
        raise RenewalError("Peloton returned an invalid token response.")
    access = validate_token(tokens.get("access_token"))
    replacement = validate_token(tokens.get("refresh_token", refresh))
    mask(access)
    mask(replacement)
    # Persist rotation first. Never repeat the grant to retry a GitHub save failure.
    persist_secret("PELOTON_REFRESH_TOKEN", replacement)
    profile = request_json(PROFILE_URL, token=access)
    if not isinstance(profile, dict) or not profile.get("id"):
        raise RenewalError("The renewed access credential was rejected by Peloton; the rotated refresh credential was retained securely.")
    persist_secret("PELOTON_TOKEN", access)
    persist_secret("PELOTON_TOKEN", access, environment=False)
    export_token(access)
    print("Peloton credentials renewed, validated and saved securely.")
    return "renewed"


if __name__ == "__main__":
    try:
        renew(force="--force" in sys.argv)
    except RenewalError as error:
        print("::error::" + str(error))
        sys.exit(1)
    except Exception:
        # Do not print tracebacks which might contain request details.
        print("::error::Credential maintenance failed. Check secure setup; no credential values have been logged.")
        sys.exit(1)
