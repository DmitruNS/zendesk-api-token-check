# zendesk-api-token-check

Zendesk turns off API tokens on April 30, 2027. Every request authenticated as `{email}/token:{api_token}` stops working that day, whether you build the header yourself or let zenpy, zendesk_api, node-zendesk, zendesk_api_client_php, go-zendesk or zendesk-java-client build it for you. Since October 27, 2026 no new API token can be created, so a token you delete or lose can't be replaced with another one. This script lists the places in your code that still use one, and the two OAuth changes around the same date, with what to move to.

One Python file, no dependencies, Python 3.8 or newer.

Run against the `example/` folder in this repo, on December 30, 2026:

```
$ python zendesk_check.py example

Already not working: 2 hit(s)
  python-requests/api_token/make_token.py:7:30  POST /api/v2/oauth/tokens
    ->  POST /oauth/tokens (Create Token for Grant Type)
      note: Zendesk: "The Create Token (POST /api/v2/oauth/tokens) endpoint is no longer
            available."
  zendesk-app/api_token/manifest.json:12:7  setting "shop_password" type password
    ->  "type": "text" with "secure": true, or OAuth
      note: Zendesk: "Starting April 29, 2026, Zendesk apps no longer support the
            "password" setting in installation settings (parameters[].type = "password"
            in manifest.json)"

2027-04-01, check by hand: refresh token flow: 1 hit(s)
  python-webapp/no_refresh/callback.py:13:24  authorization_code without refresh_token
    ->  store the refresh_token and use grant_type=refresh_token when the access token
        expires
      note: Zendesk: "Starting April 30, 2026, newly created local (non-global) OAuth
            clients will also receive the same default TTLs automatically and the
            deadline to adopt the refresh token flow is April 1, 2027." Global clients:
            required since February 2, 2026, progressively for clients in recent use. No
            refresh_token in this file: check where tokens are renewed.

2027-04-30: API tokens are deactivated: 14 hit(s)
  config/api_token/.env.example:3:1  ZENDESK_API_TOKEN
    ->  an OAuth access token (or client id and secret)
      note: the name says API token: the code that reads it sends Basic auth
  config/api_token/deploy.yml:4:3  ZD_API_TOKEN
    ->  an OAuth access token (or client id and secret)
      note: the name says API token: the code that reads it sends Basic auth
  curl/api_token/backup.sh:3:28  {email}/token Basic auth
    ->  an OAuth access token sent as Bearer
  go/api_token/main.go:13:31  NewAPITokenCredential(...)
    ->  zendesk.NewBearerTokenCredential(accessToken)
      note: go-zendesk sends APITokenCredential as {email}/token Basic auth
  java/api_token/TicketSync.java:7:17  .setToken(...)
    ->  .setOauthToken(accessToken) or
        .setOauthTokenProvider(ClientCredentialsTokenProvider...)
      note: zendesk-java-client sends setToken as {username}/token Basic auth
  node/api_token/client.js:5:3  createClient({ token })
    ->  createClient({ ..., token: <access token>, oauth: true })
      note: without oauth: true (or useOAuth: true), node-zendesk sends token as
            {username}/token Basic auth
  node/api_token/support.ts:5:3  createClient({ token })
    ->  createClient({ ..., token: <access token>, oauth: true })
      note: without oauth: true (or useOAuth: true), node-zendesk sends token as
            {username}/token Basic auth
  php/api_token/client.php:6:8  setAuth('basic', ...)
    ->  setAuth('oauth', ['token' => $accessToken])
      note: zendesk_api_client_php sends 'basic' as {username}/token Basic auth
  python-requests/api_token/export_users.py:10:26  {email}/token Basic auth
    ->  an OAuth access token sent as Bearer
  python-requests/api_token/make_token.py:8:42  {email}/token Basic auth
    ->  an OAuth access token sent as Bearer
  python-zenpy/api_token/nightly_export.py:11:5  Zenpy(**creds) with 'token'
    ->  Zenpy(subdomain=..., oauth_token=<access token>)
      note: zenpy 2.0.57, the latest release (February 19, 2026), has no OAuth flow of
            its own: get the access token with POST /oauth/tokens and pass it as
            oauth_token. Its main branch adds ClientCredentialsSession in zenpy.oauth
            (merged August 5, 2026, not released yet)
  python-zenpy/api_token/sync_tickets.py:8:5  Zenpy(token=...)
    ->  Zenpy(subdomain=..., oauth_token=<access token>)
      note: zenpy 2.0.57, the latest release (February 19, 2026), has no OAuth flow of
            its own: get the access token with POST /oauth/tokens and pass it as
            oauth_token. Its main branch adds ClientCredentialsSession in zenpy.oauth
            (merged August 5, 2026, not released yet)
  ruby/api_token/zendesk.rb:6:3  config.token =
    ->  config.access_token = <access token>
      note: zendesk_api sends config.token as {username}/token Basic auth; access_token
            is sent as Bearer
  zendesk-app/api_token/assets/main.js:6:61  {email}/token Basic auth
    ->  an OAuth access token sent as Bearer

2027-04-30, check by hand: 1 hit(s)
  zendesk-app/api_token/manifest.json:11:7  setting "api_token"
    ->  OAuth for the app (a global OAuth client if other accounts install it)
      note: if this setting holds a Zendesk API token, requests made with it stop
            working

Sources (checked 2026-12-30):
  https://developer.zendesk.com/api-reference/changelog/changelog/
  https://developer.zendesk.com/api-reference/ticketing/oauth/oauth_tokens/

How to move: an OAuth access token sent as Bearer. For an internal script, use the
client_credentials grant (POST /oauth/tokens) of a confidential OAuth client; it returns
no refresh token, so request a new access token when the old one expires. An app or
integration used by other Zendesk accounts needs a global OAuth client instead.
  https://developer.zendesk.com/api-reference/ticketing/oauth/grant_type_tokens/
Zendesk: "Existing active tokens will remain usable until April 30, 2027 unless they are
deactivated. On April 30, 2027, all remaining API tokens will be permanently
deactivated."
Zendesk: "On July 28, 2026, any token unused for 30 days or more will be deactivated." A
deactivated token can be reactivated for 60 days, then it is deleted.
Not visible in code: tokens kept in CI secrets, other tools and marketplace apps.
Zendesk lists every token in Admin Center at Apps and integrations > APIs > Zendesk API.
  https://developer.zendesk.com/api-reference/introduction/security-and-auth/
```

## Your client library hides the token

Most code that uses an API token never writes `/token`. The official and community clients add it for you:

| Client | Sends an API token when you write | Sends OAuth when you write |
|---|---|---|
| zenpy (Python) | `Zenpy(email=..., token=...)` | `Zenpy(oauth_token=...)` |
| zendesk_api (Ruby) | `config.token = ...` | `config.access_token = ...` |
| node-zendesk | `createClient({ username, token })` | `createClient({ token, oauth: true })` |
| zendesk_api_client_php | `setAuth('basic', ['username' => ..., 'token' => ...])` | `setAuth('oauth', ['token' => ...])` |
| go-zendesk | `NewAPITokenCredential(email, token)` | `NewBearerTokenCredential(token)` |
| zendesk-java-client | `.setToken(...)` | `.setOauthToken(...)` or `.setOauthTokenProvider(...)` |

The script reads each of these by its client's name, so a `token` that is already an OAuth access token stays quiet. In node-zendesk the same `token` field means either one, depending on `oauth: true`: when the flag comes from a variable, the hit is marked "check by hand".

## What changes on each date

| Date | What happens | Move to |
|---|---|---|
| Already | `POST /api/v2/oauth/tokens` (Create Token) is gone. Zendesk apps lost `"type": "password"` settings in `manifest.json` on April 29, 2026. | `POST /oauth/tokens` with a grant type. A `"type": "text"` setting with `"secure": true`, or OAuth. |
| July 28, 2026 | Zendesk: "On July 28, 2026, any token unused for 30 days or more will be deactivated." A deactivated token can be reactivated for 60 days, then it is deleted. Accounts created on or after that date can't create or use API tokens at all. | Check the token list in Admin Center before you rely on a token the scan finds. |
| April 1, 2027 | Deadline to adopt the refresh token flow for local OAuth clients. Zendesk's sentence is quoted in full in the output, because it doesn't say whether clients created before April 30, 2026 are included. | Keep the `refresh_token` from the authorization code exchange and use `grant_type=refresh_token` before the access token expires. Zendesk started requiring it for global clients on February 2, 2026, progressively for clients in recent use. |
| April 30, 2027 | All remaining API tokens are permanently deactivated, and the API token pages leave Admin Center. | An OAuth access token sent as `Authorization: Bearer`. For an internal script, the `client_credentials` grant of a confidential OAuth client (no refresh token: ask for a new access token when it expires). For an app or integration other Zendesk accounts install, a global OAuth client. |

Sources, all read on December 30, 2026:
- [Zendesk API changelog](https://developer.zendesk.com/api-reference/changelog/changelog/): "Deprecated API tokens" (June 1, 2026), "OAuth access and refresh tokens" (January 16, 2026), "Zendesk Apps framework settings" (January 14, 2026)
- [Security and authentication](https://developer.zendesk.com/api-reference/introduction/security-and-auth/)
- [OAuth Tokens for Grant Types](https://developer.zendesk.com/api-reference/ticketing/oauth/grant_type_tokens/)
- [OAuth Tokens](https://developer.zendesk.com/api-reference/ticketing/oauth/oauth_tokens/)
- [Using OAuth to authenticate Zendesk API requests in a web app](https://developer.zendesk.com/documentation/authentication/using-oauth-to-authenticate-zendesk-api-requests-in-a-web-app/)

If a page changes, open an issue and I'll update the rules.

## What it can't see

- Tokens used outside the repository: CI secrets, third-party connectors, marketplace apps, scripts on someone's laptop. Zendesk lists every token in Admin Center at Apps and integrations > APIs > Zendesk API; check it against what the scan finds.
- Credentials built at runtime from values in another file, for example a `Zenpy(**creds)` where `creds` comes from a YAML file. Names such as `ZENDESK_API_TOKEN` in `.env` and config files are reported so the trail starts somewhere.
- Whether a manifest setting named `api_token` holds a Zendesk token or another service's key. These are marked "check by hand".

The refresh check is per file: it looks for an `authorization_code` exchange on `/oauth/tokens` in a file that never mentions `refresh_token`. If you renew tokens in another file, the hit is safe to ignore.

## Usage

```
python zendesk_check.py                    # scan the current folder
python zendesk_check.py src scripts        # scan several paths
python zendesk_check.py . --json           # machine-readable output
python zendesk_check.py . --fail-on-check  # also exit 1 on "check by hand" hits
```

It exits 1 when a hit breaks a call on April 30, 2027 or has already stopped working, and 0 otherwise. Hits in comments and docs are shown, marked `(comment)` or `(docs)`, and never fail the run; hits in tests are marked `(test)` and do. It reads source, config and docs files (`.py`, `.rb`, `.js`, `.ts`, `.php`, `.go`, `.java`, `.kt`, `.sh`, `.json`, `.yaml`, `.env`, `.tf` and others), skips `node_modules`, `vendor`, virtualenvs and build folders, and skips copies of itself. Rules other than the app manifest run only in files that name Zendesk, so a GitHub or Google `/token` endpoint in the next file stays quiet.

In a terminal, long lines wrap to its width, and a finding that doesn't fit puts its replacement on the next line, under `->`. Piped or redirected output keeps one finding per line. The example above is an 88-column terminal.

Tested on the source of the six clients above and on Zendesk's own [demo_apps](https://github.com/zendesk/demo_apps) and [app_scaffolds](https://github.com/zendesk/app_scaffolds): 82 hits, each read by hand. The two false positives found there (an attachment upload token in Ruby, a function named `createClient`) are now covered by tests.

### In CI

```yaml
# .github/workflows/zendesk-api-token.yml
name: zendesk-api-token
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: curl -fsSLO https://raw.githubusercontent.com/DmitruNS/zendesk-api-token-check/main/zendesk_check.py
      - run: python3 zendesk_check.py .
```

## Tests

```
python -m unittest -v test_zendesk_check
```

## Need it done before the date?

I can do the migration for a fixed price: every API token call moved to OAuth (`client_credentials` for internal scripts, a global OAuth client for apps other accounts install), refresh handling added where it's missing, each changed call run against a Zendesk account you choose (a sandbox or a test account) before the deadline. Open an issue titled "Migration help" with the scan output, and I'll reply with a price and a date.

Fixed prices, the $49 audit and how ordering works are on one page: https://crewzo.dev/zendesk/

## License

MIT
