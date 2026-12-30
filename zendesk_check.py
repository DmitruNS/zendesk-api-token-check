#!/usr/bin/env python3
"""Find code that stops working when Zendesk turns off API tokens on April 30, 2027.

Zero dependencies. Python 3.8+.

    python zendesk_check.py path/to/repo
    python zendesk_check.py . --json
    python zendesk_check.py . --fail-on-check   # CI: also fail on "check by hand" hits

What it looks for, by date:
  already     POST /api/v2/oauth/tokens (Create Token, removed); "password" settings in a
              Zendesk app manifest.json (unsupported since April 29, 2026)
  2027-04-01  OAuth authorization_code flows that never handle refresh_token (check by hand:
              the changelog sentence is quoted in the note, word for word)
  2027-04-30  API token auth: "{email}/token:{token}" Basic auth in any language, and the
              API token options of zenpy, zendesk_api (Ruby), node-zendesk,
              zendesk_api_client_php, go-zendesk and zendesk-java-client; ZENDESK_*API_TOKEN
              names in .env and config files

Exit code 1 when a hit breaks a call (2027-04-30) or already fails. Hits in comments and
docs are shown but never fail the run. Sources (checked 2026-12-30) are in SOURCES below.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import textwrap
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

DATA_CHECKED = "2026-12-30"
DOCS = "https://developer.zendesk.com/"

SOURCES: Dict[str, str] = {
    "changelog": DOCS + "api-reference/changelog/changelog/",
    "auth": DOCS + "api-reference/introduction/security-and-auth/",
    "grant-types": DOCS + "api-reference/ticketing/oauth/grant_type_tokens/",
    "oauth-tokens": DOCS + "api-reference/ticketing/oauth/oauth_tokens/",
    "web-app": DOCS + "documentation/authentication/using-oauth-to-authenticate-zendesk-api-requests-in-a-web-app/",
}

# Word for word from the changelog entries (checked 2026-12-30).
QUOTE_TOKENS = ("Existing active tokens will remain usable until April 30, 2027 unless they are "
                "deactivated. On April 30, 2027, all remaining API tokens will be permanently deactivated.")
QUOTE_REFRESH = ("Starting April 30, 2026, newly created local (non-global) OAuth clients will also "
                 "receive the same default TTLs automatically and the deadline to adopt the refresh "
                 "token flow is April 1, 2027.")
QUOTE_UNUSED = "On July 28, 2026, any token unused for 30 days or more will be deactivated."
QUOTE_ZAF = ('Starting April 29, 2026, Zendesk apps no longer support the "password" setting in '
             'installation settings')

TOKENS_DEADLINE = "2027-04-30"
REFRESH_DEADLINE = "2027-04-01"

BREAKS, CHECK, GONE = "breaks", "check", "gone"

INTERNAL = "an OAuth access token sent as Bearer"
CLIENT_CREDENTIALS_NOTE = ("For an internal script, use the client_credentials grant (POST /oauth/tokens) "
                           "of a confidential OAuth client; it returns no refresh token, so request a new "
                           "access token when the old one expires. An app or integration used by other "
                           "Zendesk accounts needs a global OAuth client instead.")


class Finding(NamedTuple):
    path: str
    line: int
    column: int
    match: str
    deadline: str      # "2027-04-30", "2027-04-01" or "already"
    level: str         # "breaks", "check" or "gone"
    replacement: str
    note: str
    source: str
    text: str
    where: str         # "", "comment", "docs" or "test"


ZENDESK_WORD = re.compile(r"zendesk|zenpy|zafclient", re.I)

# "{email}/token:{token}" and "{email}" + "/token": the API token form of Basic auth.
TOKEN_SUFFIX = re.compile(r"/token(?=:|[\"'`])")
SEGMENT_STOP = re.compile(r"[\s\"'`(),=]")

ZENPY_CALL = re.compile(r"\bZenpy\s*\(")
KW_TOKEN = re.compile(r"(?<![\w.])token\s*=(?!=)")
DICT_TOKEN = re.compile(r"[\"']token[\"']\s*:")
SPLAT = re.compile(r"\*\*\s*([A-Za-z_]\w*)")

RUBY_TOKEN = re.compile(r"\b(\w+)\.token\s*=(?![=~])")
RUBY_BLOCK = re.compile(r"ZendeskAPI::Client\.new\s*(?:do|\{)\s*\|\s*(\w+)\s*\|")

NODE_CALL = re.compile(r"(?<!function )\bcreateClient\s*\(")
NODE_TOKEN_KEY = re.compile(r"(?<![\w.$])token\s*(?=[:,}\n]|$)")
NODE_OAUTH_FLAG = re.compile(r"(?<![\w.$])(?:oauth|useOAuth)\s*:\s*([^,}\n]+)")

PHP_SET_AUTH = re.compile(r"->\s*setAuth\s*\(\s*([^,)]+)")

GO_TOKEN = re.compile(r"\bNewAPITokenCredential\s*\(")
JAVA_TOKEN = re.compile(r"\.setToken\s*\(")

CREATE_TOKEN = re.compile(r"/api/v2/oauth/tokens(?:\.json)?(?![\w/.-])")
POST_WORD = re.compile(r"post", re.I)
GRANT_TOKENS = re.compile(r"/oauth/tokens(?![\w/.-])")
AUTH_CODE = re.compile(r"authorization_code")
REFRESH = re.compile(r"refresh_token")

ENV_NAME = re.compile(r"(?<![\w.-])((?:zendesk|zd)[A-Za-z0-9_.-]*)", re.I)
ENV_OAUTH = re.compile(r"oauth|access|bearer|refresh|client|secret|sunshine|smooch|chat|zopim|widget|jwt|webhook|signing",
                       re.I)
ENV_API_TOKEN = re.compile(r"api[_.-]?token", re.I)
CONFIG_EXT = {".env", ".yml", ".yaml", ".json", ".toml", ".ini", ".cfg", ".conf", ".properties", ".tf",
              ".tfvars", ".hcl"}

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "vendor", ".venv", "venv", "env", "__pycache__",
    "site-packages", "dist", "build", ".next", ".nuxt", "target", ".tox", ".mypy_cache",
    ".pytest_cache", "coverage", ".idea", ".vscode", ".bundle",
}
TEXT_EXT = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rb", ".php", ".java", ".kt",
    ".kts", ".scala", ".cs", ".swift", ".rs", ".sh", ".bash", ".zsh", ".ps1", ".json", ".jsonc",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env", ".properties", ".tf", ".tfvars",
    ".hcl", ".md", ".mdx", ".txt", ".rst", ".html", ".vue", ".svelte", ".erb", ".ipynb", ".xml",
    ".gradle", ".http",
}
TEXT_NAMES = {"Dockerfile", "Makefile", "Procfile", "Rakefile", "Gemfile", ".env"}
DOC_EXT = {".md", ".mdx", ".txt", ".rst"}
TEST_DIRS = {"test", "tests", "spec", "specs", "__tests__", "fixtures", "testdata"}
TEST_FILE = re.compile(r"(^test_.*\.py$|_test\.(py|go)$|\.(test|spec)\.[jt]sx?$|Test\.(java|kt)$|_spec\.rb$|Test\.php$)")
COMMENT_START = ("#", "//", "/*", "*", "--", "<!--", ";")
MAX_BYTES = 2_000_000


def _line_col(text: str, offset: int) -> Tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    return line, offset - (text.rfind("\n", 0, offset) + 1) + 1


def _line_text(text: str, line: int) -> str:
    lines = text.splitlines()
    return lines[line - 1].strip()[:200] if 0 < line <= len(lines) else ""


def _balanced(text: str, start: int, open_ch: str, close_ch: str) -> str:
    """Text from start (an opening bracket) to its closing bracket, or to the end of the text."""
    depth = 0
    for i in range(start, min(len(text), start + 20_000)):
        ch = text[i]
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return text[start:start + 20_000]


def _where(path: str, line_text: str) -> str:
    if line_text.startswith(COMMENT_START):
        return "comment"
    ext = os.path.splitext(path)[1].lower()
    if ext in DOC_EXT:
        return "docs"
    parts = re.split(r"[\\/]", path)
    if TEST_FILE.search(parts[-1]) or any(p.lower() in TEST_DIRS for p in parts[:-1]):
        return "test"
    return ""


class _Emitter:
    def __init__(self, text: str, path: str) -> None:
        self.text, self.path = text, path
        self.seen: Set[Tuple[int, str]] = set()
        self.out: List[Finding] = []

    def add(self, offset: int, match: str, deadline: str, level: str, replacement: str, note: str,
            source: str) -> None:
        line, col = _line_col(self.text, offset)
        if (line, deadline) in self.seen:
            return
        self.seen.add((line, deadline))
        line_text = _line_text(self.text, line)
        self.out.append(Finding(self.path, line, col, match, deadline, level, replacement, note,
                                SOURCES[source], line_text, _where(self.path, line_text)))


def _token_suffix(e: _Emitter) -> None:
    for m in TOKEN_SUFFIX.finditer(e.text):
        before = e.text[max(0, m.start() - 200):m.start()]
        stops = list(SEGMENT_STOP.finditer(before))
        segment = before[stops[-1].end():] if stops else before
        # "/oauth/token", "https://host/token", "/v1/token": a URL path, not "{email}/token".
        if "/" in segment or segment.lower().endswith("oauth"):
            continue
        e.add(m.start(), "{email}/token Basic auth", TOKENS_DEADLINE, BREAKS, INTERNAL, "", "changelog")


def _zenpy(e: _Emitter) -> None:
    text = e.text
    replacement = "Zenpy(subdomain=..., oauth_token=<access token>)"
    note = ("zenpy 2.0.57, the latest release (February 19, 2026), has no OAuth flow of its own: get the "
            "access token with POST /oauth/tokens and pass it as oauth_token. Its main branch adds "
            "ClientCredentialsSession in zenpy.oauth (merged August 5, 2026, not released yet)")
    for call in ZENPY_CALL.finditer(text):
        args_start = call.end() - 1
        args = _balanced(text, args_start, "(", ")")
        kw = KW_TOKEN.search(args)
        if kw:
            e.add(args_start + kw.start(), "Zenpy(token=...)", TOKENS_DEADLINE, BREAKS, replacement, note,
                  "changelog")
            continue
        for splat in SPLAT.finditer(args):
            name = re.escape(splat.group(1))
            hit = None
            for assign in re.finditer(r"\b" + name + r"\s*(?::[^=\n]+)?=\s*(\{|dict\s*\()", text):
                body_start = assign.end() - 1
                body = _balanced(text, body_start, text[body_start], "}" if text[body_start] == "{" else ")")
                key = DICT_TOKEN.search(body) or (KW_TOKEN.search(body) if body.startswith("(") else None)
                if key:
                    hit = body_start + key.start()
                    break
            if hit is None:
                key = DICT_TOKEN.search(text)
                hit = key.start() if key else None
            if hit is not None:
                e.add(hit, "Zenpy(**creds) with 'token'", TOKENS_DEADLINE, BREAKS, replacement, note,
                      "changelog")


def _ruby(e: _Emitter) -> None:
    if "ZendeskAPI" not in e.text:
        return
    # Only the client configuration: the block variable of ZendeskAPI::Client.new, or a *config receiver.
    # Resources have their own token fields (attachment uploads), so self.token = ... stays quiet.
    receivers = {m.group(1) for m in RUBY_BLOCK.finditer(e.text)}
    for m in RUBY_TOKEN.finditer(e.text):
        if m.group(1) not in receivers and not m.group(1).lower().endswith("config"):
            continue
        e.add(m.start(), "config.token =", TOKENS_DEADLINE, BREAKS, "config.access_token = <access token>",
              "zendesk_api sends config.token as {username}/token Basic auth; access_token is sent as "
              "Bearer", "changelog")


def _node_options(text: str, arg_start: int) -> Optional[Tuple[int, str]]:
    """The options object passed to createClient: inline, or a const/let/var in the same file."""
    rest = text[arg_start + 1:]
    stripped = rest.lstrip()
    start = arg_start + 1 + (len(rest) - len(stripped))
    if stripped.startswith("{"):
        return start, _balanced(text, start, "{", "}")
    ident = re.match(r"[A-Za-z_$][\w$]*", stripped)
    if not ident:
        return None
    decl = re.search(r"\b(?:const|let|var)\s+" + re.escape(ident.group(0)) + r"\s*(?::[^=\n]+)?=\s*\{", text)
    if not decl:
        return None
    return decl.end() - 1, _balanced(text, decl.end() - 1, "{", "}")


def _node(e: _Emitter) -> None:
    if "node-zendesk" not in e.text:
        return
    for call in NODE_CALL.finditer(e.text):
        found = _node_options(e.text, call.end() - 1)
        if found is None:
            e.add(call.start(), "createClient(options)", TOKENS_DEADLINE, CHECK,
                  "createClient({ ..., token: <access token>, oauth: true })",
                  "the options are built elsewhere: without oauth: true, node-zendesk sends token as "
                  "{username}/token Basic auth", "changelog")
            continue
        start, obj = found
        key = NODE_TOKEN_KEY.search(obj)
        if not key:
            continue
        flag = NODE_OAUTH_FLAG.search(obj)
        value = flag.group(1).strip() if flag else "false"
        if value == "true":
            continue
        level = BREAKS if value == "false" else CHECK
        note = ("without oauth: true (or useOAuth: true), node-zendesk sends token as {username}/token "
                "Basic auth")
        if level == CHECK:
            note = f"oauth is set from {value}: if it is false, this is API token auth. " + note
        e.add(start + key.start(), "createClient({ token })", TOKENS_DEADLINE, level,
              "createClient({ ..., token: <access token>, oauth: true })", note, "changelog")


def _php(e: _Emitter) -> None:
    for m in PHP_SET_AUTH.finditer(e.text):
        strategy = m.group(1).strip()
        bare = strategy.strip("'\"").lower()
        if bare == "oauth" or strategy.endswith("::OAUTH"):
            continue
        level = BREAKS if bare == "basic" or strategy.endswith("::BASIC") else CHECK
        note = "zendesk_api_client_php sends 'basic' as {username}/token Basic auth"
        if level == CHECK:
            note = f"the strategy comes from {strategy}: if it is 'basic', this is API token auth. " + note
        e.add(m.start(), "setAuth('basic', ...)", TOKENS_DEADLINE, level,
              "setAuth('oauth', ['token' => $accessToken])", note, "changelog")


def _go(e: _Emitter) -> None:
    for m in GO_TOKEN.finditer(e.text):
        e.add(m.start(), "NewAPITokenCredential(...)", TOKENS_DEADLINE, BREAKS,
              "zendesk.NewBearerTokenCredential(accessToken)",
              "go-zendesk sends APITokenCredential as {email}/token Basic auth",
              "changelog")


def _java(e: _Emitter) -> None:
    for m in JAVA_TOKEN.finditer(e.text):
        e.add(m.start(), ".setToken(...)", TOKENS_DEADLINE, BREAKS,
              ".setOauthToken(accessToken) or .setOauthTokenProvider(ClientCredentialsTokenProvider...)",
              "zendesk-java-client sends setToken as {username}/token Basic auth",
              "changelog")


def _create_token(e: _Emitter) -> None:
    lines = e.text.splitlines()
    for m in CREATE_TOKEN.finditer(e.text):
        line, _ = _line_col(e.text, m.start())
        window = "\n".join(lines[max(0, line - 4):line + 3])
        if not POST_WORD.search(window):
            continue
        e.add(m.start(), "POST /api/v2/oauth/tokens", "already", GONE,
              "POST /oauth/tokens (Create Token for Grant Type)",
              "Zendesk: \"The Create Token (POST /api/v2/oauth/tokens) endpoint is no longer available.\"",
              "oauth-tokens")


def _refresh(e: _Emitter) -> None:
    text = e.text
    if not GRANT_TOKENS.search(text) or REFRESH.search(text):
        return
    m = AUTH_CODE.search(text)
    if m:
        e.add(m.start(), "authorization_code without refresh_token", REFRESH_DEADLINE, CHECK,
              "store the refresh_token and use grant_type=refresh_token when the access token expires",
              "Zendesk: \"" + QUOTE_REFRESH + "\" Global clients: required since February 2, 2026, "
              "progressively for clients in recent use. "
              "No refresh_token in this file: check where tokens are renewed.", "changelog")


def _env_names(e: _Emitter) -> None:
    for m in ENV_NAME.finditer(e.text):
        name = m.group(1)
        if "token" not in name.lower() or ENV_OAUTH.search(name):
            continue
        level = BREAKS if ENV_API_TOKEN.search(name) else CHECK
        note = "the name says API token: the code that reads it sends Basic auth" if level == BREAKS else (
            "a Zendesk token setting: if it holds an API token (not an OAuth access token), it stops working")
        e.add(m.start(1), name, TOKENS_DEADLINE, level, "an OAuth access token (or client id and secret)",
              note, "changelog")


def scan_text(text: str, path: str) -> List[Finding]:
    """Findings in one file. Rules other than the app manifest run only in files that name Zendesk."""
    e = _Emitter(text, path)
    name = os.path.basename(path)
    if name == "manifest.json":
        e.out.extend(scan_manifest(text, path))
    if not ZENDESK_WORD.search(text):
        return e.out
    ext = os.path.splitext(name)[1].lower()
    _create_token(e)
    _refresh(e)
    _token_suffix(e)
    if ext == ".py" or ext == ".ipynb":
        _zenpy(e)
    if ext in {".rb", ".erb"} or name in {"Rakefile", "Gemfile"}:
        _ruby(e)
    if ext in {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"}:
        _node(e)
    if ext == ".php":
        _php(e)
    if ext == ".go":
        _go(e)
    if ext in {".java", ".kt", ".kts", ".scala"}:
        _java(e)
    if ext in CONFIG_EXT or name.startswith(".env"):
        _env_names(e)
    return e.out


def scan_manifest(text: str, path: str) -> Iterator[Finding]:
    """A Zendesk app manifest: "password" settings are gone; settings named *token* need a look."""
    try:
        data = json.loads(text)
    except ValueError:
        return
    if not isinstance(data, dict) or not ("frameworkVersion" in data or "location" in data):
        return
    params = data.get("parameters")
    if not isinstance(params, list):
        return
    for p in params:
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            continue
        name = p["name"]
        m = re.search(r'"name"\s*:\s*"' + re.escape(name) + '"', text)
        offset = m.start() if m else 0
        line, col = _line_col(text, offset)
        line_text = _line_text(text, line)
        if p.get("type") == "password":
            yield Finding(path, line, col, f'setting "{name}" type password', "already", GONE,
                          '"type": "text" with "secure": true, or OAuth',
                          "Zendesk: \"" + QUOTE_ZAF + " (parameters[].type = \"password\" in manifest.json)\"",
                          SOURCES["changelog"], line_text, "")
        elif "token" in name.lower() and not ENV_OAUTH.search(name):
            yield Finding(path, line, col, f'setting "{name}"', TOKENS_DEADLINE, CHECK,
                          "OAuth for the app (a global OAuth client if other accounts install it)",
                          "if this setting holds a Zendesk API token, requests made with it stop working",
                          SOURCES["changelog"], line_text, "")


def iter_files(root: str) -> Iterator[str]:
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            ext = os.path.splitext(name)[1].lower()
            if ext in TEXT_EXT or name in TEXT_NAMES or name.startswith(".env"):
                yield os.path.join(dirpath, name)


SELF_NAME = "zendesk_check.py"  # this scanner names every pattern it looks for, so copies of it are skipped


def scan_path(root: str) -> List[Finding]:
    out: List[Finding] = []
    for path in iter_files(root):
        if os.path.basename(path) == SELF_NAME:
            continue
        try:
            if os.path.getsize(path) > MAX_BYTES:
                continue
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        rel = os.path.relpath(path, root) if os.path.isdir(root) else path
        out.extend(scan_text(text, rel.replace(os.sep, "/")))
    return out


GROUPS = [
    ("already", GONE, "Already not working"),
    (REFRESH_DEADLINE, CHECK, "2027-04-01, check by hand: refresh token flow"),
    (TOKENS_DEADLINE, BREAKS, "2027-04-30: API tokens are deactivated"),
    (TOKENS_DEADLINE, CHECK, "2027-04-30, check by hand"),
]


def fails(f: Finding, include_check: bool = False) -> bool:
    if f.where in ("comment", "docs"):
        return False
    return f.level in (BREAKS, GONE) or (include_check and f.level == CHECK)


def wrap(line: str, width: Optional[int], indent: str) -> List[str]:
    """Break a line at spaces so it fits the terminal. Words longer than the width stay whole."""
    if not width or len(line) <= width:
        return [line]
    lead = line[:len(line) - len(line.lstrip(" "))]  # textwrap drops it when the first word is too long
    return textwrap.wrap(line.lstrip(" "), width=width, initial_indent=lead, subsequent_indent=indent,
                         break_long_words=False, break_on_hyphens=False) or [line]


def hit_lines(f: Finding, width: Optional[int]) -> List[str]:
    """Too wide for the terminal: the replacement moves under the match, starting with "->"."""
    where = f"  ({f.where})" if f.where else ""
    line = f"  {f.path}:{f.line}:{f.column}  {f.match}{where}  ->  {f.replacement}"
    if not width or len(line) <= width:
        return [line]
    return (wrap(f"  {f.path}:{f.line}:{f.column}  {f.match}{where}", width, "    ")
            + wrap(f"    ->  {f.replacement}", width, "        "))


def render_text(findings: Sequence[Finding], width: Optional[int] = None) -> str:
    lines: List[str] = []
    if not findings:
        lines.extend(wrap(f"No Zendesk API token hits found (data checked {DATA_CHECKED}).", width, ""))
    for deadline, level, title in GROUPS:
        group = [f for f in findings if f.deadline == deadline and f.level == level]
        if not group:
            continue
        lines.append("")
        lines.append(f"{title}: {len(group)} hit(s)")
        for f in group:
            lines.extend(hit_lines(f, width))
            if f.note:
                lines.extend(wrap(f"      note: {f.note}", width, " " * 12))
    sources = sorted({f.source for f in findings})
    if sources:
        lines.append("")
        lines.append(f"Sources (checked {DATA_CHECKED}):")
        lines.extend(f"  {s}" for s in sources)
    lines.append("")
    if any(f.deadline == TOKENS_DEADLINE for f in findings):
        lines.extend(wrap("How to move: " + INTERNAL + ". " + CLIENT_CREDENTIALS_NOTE, width, ""))
        lines.append(f"  {SOURCES['grant-types']}")
    lines.extend(wrap("Zendesk: \"" + QUOTE_TOKENS + "\"", width, ""))
    lines.extend(wrap("Zendesk: \"" + QUOTE_UNUSED + "\" A deactivated token can be reactivated for 60 days, "
                      "then it is deleted.", width, ""))
    lines.extend(wrap("Not visible in code: tokens kept in CI secrets, other tools and marketplace apps. "
                      "Zendesk lists every token in Admin Center at Apps and integrations > APIs > Zendesk API.",
                      width, ""))
    lines.append(f"  {SOURCES['auth']}")
    return "\n".join(lines).lstrip("\n") + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="Find code that stops working when Zendesk turns off API tokens on April 30, 2027.")
    p.add_argument("paths", nargs="*", default=["."], help="files or directories to scan (default: .)")
    p.add_argument("--json", action="store_true", help="print findings as JSON")
    p.add_argument("--fail-on-check", action="store_true",
                   help="also exit 1 on hits marked 'check by hand'")
    args = p.parse_args(argv)

    findings: List[Finding] = []
    for root in args.paths:
        if not os.path.exists(root):
            print(f"zendesk_check: no such path: {root}", file=sys.stderr)
            return 2
        findings.extend(scan_path(root))
    order = {(d, lv): i for i, (d, lv, _) in enumerate(GROUPS)}
    findings.sort(key=lambda f: (order.get((f.deadline, f.level), 9), f.path, f.line, f.column))

    if args.json:
        print(json.dumps({"checked": DATA_CHECKED, "findings": [f._asdict() for f in findings]}, indent=2))
    else:
        # In a terminal, long lines break at spaces to fit its width; piped output keeps one finding per line.
        width = shutil.get_terminal_size().columns if sys.stdout.isatty() else None
        sys.stdout.write(render_text(findings, width))

    return 1 if any(fails(f, args.fail_on_check) for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
