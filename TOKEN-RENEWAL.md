# Secure Peloton Credential Renewal

The Update button validates authentication before collecting workouts and renews
OAuth access credentials when rejected, opaque, or within seven days of expiry.
The separate daily maintenance workflow refreshes credentials without publishing
new workout data. Automatic maintenance is disabled until secure setup succeeds.

## One-time secure setup

Use repository Settings → Environments → `peloton-authentication`. This environment
is restricted to the main branch. Enter values in GitHub's secret form, never in
chat, issues, source files, workflow inputs, command arguments, or screenshots.

1. Add environment secret `PELOTON_REFRESH_TOKEN`: a legitimate refresh credential
   issued through your own Peloton OAuth sign-in with offline access. Use the
   matching client configuration. Do not use an access/ID token, password, browser
   cookie, or a third-party token-extraction service as a substitute. If your
   Peloton client does not issue refresh credentials, automatic OAuth renewal
   cannot be activated for that client; use secure manual access-token replacement.
2. Add environment variable `PELOTON_CLIENT_ID`: the public OAuth client ID that
   issued that refresh credential. Tokens from different clients are not interchangeable.
3. Add environment secret `PELOTON_SECRET_WRITE_TOKEN`: a fine-grained GitHub token
   restricted to this repository with **Environments: read and write** and
   **Secrets: read and write**, plus the automatically required metadata access.
   No source-code write, Actions administration, or account-wide access is needed.
   GitHub's ordinary workflow token cannot update Actions secrets. Choose an
   expiration appropriate to your account policy and replace this writer before
   it expires; its expiration is separate from Peloton authentication.
4. Run **Actions → Maintain Peloton authentication → Run workflow** on main.
   It saves the rotated refresh token first, validates the new access token, then
   updates the environment and repository `PELOTON_TOKEN`. GitHub CLI encrypts
   secrets with GitHub's public key; values are passed on stdin and never logged.
5. After that workflow succeeds, run the normal Update action. Once both succeed,
   set repository variable `PELOTON_AUTO_RENEW_ENABLED=true` to enable daily
   credential maintenance. Do not enable it while setup or permissions are incomplete.

The existing repository access token continues to work before setup as long as
Peloton accepts it. Do not replace it prematurely. Successful initial renewal
creates the authoritative environment access token automatically.

## Rotation and recovery

Both credential-consuming jobs share the same concurrency group and environment.
Environment secrets are read when the job starts rather than when the run queues,
preventing queued jobs from using an older, already-rotated refresh credential.
Only trusted main-branch workflows receive these secrets. Pull-request validation
uses synthetic fixtures and no credentials.

Secret writes are retried without repeating a refresh grant. If saving a rotated
refresh token fails, obtain a fresh OAuth sign-in securely rather than repeatedly
running the old refresh token. Keep GitHub failure notifications enabled.

Revocation, absolute refresh-token expiry, or expiration of the secret-writer
credential can still require intervention. Automatic refresh cannot guarantee
permanent access and does not bypass Peloton authentication requirements.
