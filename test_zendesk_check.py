import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

import zendesk_check as zc

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "example")
ZD = "# zendesk\n"


def hits(text, path="x.py"):
    return [(f.match, f.deadline, f.level) for f in zc.scan_text(text, path)]


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run(argv):
    buf = StringIO()
    with redirect_stdout(buf):
        code = zc.main(argv)
    return code, buf.getvalue()


BASIC = ("{email}/token Basic auth", "2027-04-30", "breaks")


class TokenSuffixTests(unittest.TestCase):
    def test_every_spelling_of_email_slash_token(self):
        for text in ['auth = (f"{email}/token", api_token)',
                     "auth = (email + '/token', api_token)",
                     'user = "%s/token" % email',
                     'user = "{}/token".format(email)',
                     "const auth = `${user}/token:${token}`;",
                     'curl -u "$ZENDESK_EMAIL/token:$ZENDESK_API_TOKEN" https://acme.zendesk.com/api/v2/users.json',
                     "curl -u admin@acme.example/token:abc123 https://acme.zendesk.com/api/v2/tickets.json",
                     '$user = $email . "/token";',
                     'user := fmt.Sprintf("%s/token", email)',
                     'auth = "#{email}/token"',
                     "headers: { Authorization: 'Basic {{setting.email}}/token:{{setting.token}}' }"]:
            self.assertEqual(hits(ZD + text), [BASIC], text)

    def test_url_paths_ending_in_token_stay_quiet(self):
        for text in ['url = "https://oauth2.googleapis.com/token"', "fetch('/oauth/token')",
                     'path = "/v1/token"', 'BASE + "/api/token"', 'x = "https://acme.zendesk.com/oauth/tokens"']:
            self.assertEqual(hits(ZD + text), [], text)

    def test_needs_a_zendesk_file(self):
        self.assertEqual(hits('auth = (f"{email}/token", api_token)'), [])

    def test_comment_and_docs_are_marked_and_do_not_fail(self):
        f = zc.scan_text(ZD + '# auth = (f"{email}/token", t)', "a.py")[0]
        self.assertEqual(f.where, "comment")
        self.assertFalse(zc.fails(f))
        f = zc.scan_text('Zendesk: curl -u "me@x.example/token:abc"', "README.md")[0]
        self.assertEqual(f.where, "docs")
        self.assertFalse(zc.fails(f))

    def test_tests_are_marked_and_still_fail(self):
        f = zc.scan_text(ZD + 'auth = (f"{e}/token", t)', "tests/test_sync.py")[0]
        self.assertEqual(f.where, "test")
        self.assertTrue(zc.fails(f))


class ClientTests(unittest.TestCase):
    def test_zenpy_token_keyword(self):
        self.assertEqual(hits("from zenpy import Zenpy\nc = Zenpy(subdomain='a', email=e, token=t)")[0][:2],
                         ("Zenpy(token=...)", "2027-04-30"))
        self.assertEqual(hits("from zenpy import Zenpy\nc = Zenpy(subdomain='a', oauth_token=t)"), [])

    def test_zenpy_splat(self):
        text = "from zenpy import Zenpy\ncreds = {'email': e, 'token': t, 'subdomain': 's'}\nc = Zenpy(**creds)"
        self.assertEqual(hits(text)[0][0], "Zenpy(**creds) with 'token'")
        text = "from zenpy import Zenpy\ncreds = dict(email=e, token=t)\nc = Zenpy(**creds)"
        self.assertEqual(hits(text)[0][0], "Zenpy(**creds) with 'token'")
        text = "from zenpy import Zenpy\ncreds = {'oauth_token': t, 'subdomain': 's'}\nc = Zenpy(**creds)"
        self.assertEqual(hits(text), [])

    def test_ruby(self):
        text = "ZendeskAPI::Client.new do |config|\n  config.username = u\n  config.token = t\nend"
        self.assertEqual(hits(text, "z.rb"), [("config.token =", "2027-04-30", "breaks")])
        text = "ZendeskAPI::Client.new do |config|\n  config.access_token = t\nend"
        self.assertEqual(hits(text, "z.rb"), [])
        self.assertEqual(hits("# ZendeskAPI\nif config.token == nil", "z.rb"), [])
        self.assertEqual(hits("# ZendeskAPI\nclass Attachment\n  def save\n    self.token = upload.token\n  end\nend",
                              "z.rb"), [])
        self.assertEqual(hits("client = ZendeskAPI::Client.new { |c| c.token = t }", "z.rb")[0][0], "config.token =")
        self.assertEqual(hits("# ZendeskAPI\nclient.config.token = t", "z.rb")[0][0], "config.token =")

    def test_node(self):
        base = "const zendesk = require('node-zendesk');\n"
        self.assertEqual(hits(base + "zendesk.createClient({ username: u, token: t, subdomain: 's' });", "c.js"),
                         [("createClient({ token })", "2027-04-30", "breaks")])
        self.assertEqual(hits(base + "zendesk.createClient({ token: t, oauth: true, subdomain: 's' });", "c.js"), [])
        self.assertEqual(hits(base + "zendesk.createClient({ token: t, useOAuth: true });", "c.js"), [])
        self.assertEqual(hits(base + "zendesk.createClient({ token: t, oauth: false });", "c.js")[0][2], "breaks")
        self.assertEqual(hits(base + "zendesk.createClient({ token, oauth: cfg.oauth });", "c.js")[0][2], "check")
        self.assertEqual(hits(base + "const o = { username: u, token };\nzendesk.createClient(o);", "c.ts")[0][2],
                         "breaks")
        self.assertEqual(hits(base + "zendesk.createClient(loadOptions());", "c.js")[0][2], "check")
        self.assertEqual(hits(base + "zendesk.createClient({ username: u, password: p });", "c.js"), [])

    def test_node_function_definition_is_not_a_call(self):
        self.assertEqual(hits("// node-zendesk\nfunction createClient(options) {\n  return new Client(options);\n}", "i.js"), [])

    def test_node_needs_node_zendesk(self):
        self.assertEqual(hits("// zendesk\nredis.createClient({ token: t });", "c.js"), [])

    def test_php(self):
        self.assertEqual(hits("<?php // Zendesk\n$c->setAuth('basic', ['username' => $u, 'token' => $t]);", "c.php"),
                         [("setAuth('basic', ...)", "2027-04-30", "breaks")])
        self.assertEqual(hits("<?php // Zendesk\n$c->setAuth(Auth::BASIC, $o);", "c.php")[0][2], "breaks")
        self.assertEqual(hits("<?php // Zendesk\n$c->setAuth('oauth', ['token' => $t]);", "c.php"), [])
        self.assertEqual(hits("<?php // Zendesk\n$c->setAuth(Auth::OAUTH, $o);", "c.php"), [])
        self.assertEqual(hits("<?php // Zendesk\n$c->setAuth($strategy, $o);", "c.php")[0][2], "check")

    def test_go(self):
        self.assertEqual(hits('// go-zendesk\nc.SetCredential(zendesk.NewAPITokenCredential(e, t))', "m.go")[0][0],
                         "NewAPITokenCredential(...)")
        self.assertEqual(hits('// go-zendesk\nc.SetCredential(zendesk.NewBearerTokenCredential(t))', "m.go"), [])

    def test_java(self):
        text = "import org.zendesk.client.v2.Zendesk;\nnew Zendesk.Builder(u).setUsername(e).setToken(t).build();"
        self.assertEqual(hits(text, "S.java")[0][0], ".setToken(...)")
        text = "import org.zendesk.client.v2.Zendesk;\nnew Zendesk.Builder(u).setOauthToken(t).build();"
        self.assertEqual(hits(text, "S.java"), [])


class OAuthTests(unittest.TestCase):
    def test_create_token_needs_post(self):
        self.assertEqual(hits(ZD + 'requests.post("https://a.zendesk.com/api/v2/oauth/tokens.json", json=b)'),
                         [("POST /api/v2/oauth/tokens", "already", "gone")])
        self.assertEqual(hits(ZD + 'requests.get("https://a.zendesk.com/api/v2/oauth/tokens.json")'), [])
        self.assertEqual(hits(ZD + 'requests.post("https://a.zendesk.com/api/v2/oauth/tokens/delete_many")'), [])

    def test_refresh_check(self):
        text = ZD + 'URL = "https://a.zendesk.com/oauth/tokens"\nbody = {"grant_type": "authorization_code"}'
        found = list(zc.scan_text(text, "cb.py"))
        self.assertEqual([(f.deadline, f.level) for f in found], [("2027-04-01", "check")])
        self.assertIn(zc.QUOTE_REFRESH, found[0].note)
        self.assertFalse(zc.fails(found[0]))
        self.assertTrue(zc.fails(found[0], include_check=True))
        self.assertEqual(hits(text + '\nrenew = {"grant_type": "refresh_token"}'), [])
        self.assertEqual(hits(ZD + 'body = {"grant_type": "authorization_code"}'), [])

    def test_quotes_match_the_changelog_wording(self):
        self.assertIn("April 1, 2027", zc.QUOTE_REFRESH)
        self.assertIn("On April 30, 2027, all remaining API tokens will be permanently deactivated.",
                      zc.QUOTE_TOKENS)


class ConfigTests(unittest.TestCase):
    def test_env_names(self):
        self.assertEqual(hits("ZENDESK_API_TOKEN=abc", ".env"), [("ZENDESK_API_TOKEN", "2027-04-30", "breaks")])
        self.assertEqual(hits("ZENDESK_TOKEN=abc", ".env.production")[0][2], "check")
        for name in ["ZENDESK_OAUTH_TOKEN", "ZENDESK_ACCESS_TOKEN", "ZENDESK_REFRESH_TOKEN",
                     "ZENDESK_CLIENT_SECRET", "ZENDESK_SUNSHINE_KEY_SECRET", "ZENDESK_EMAIL"]:
            self.assertEqual(hits(name + "=abc", ".env"), [], name)

    def test_env_names_only_in_config_files(self):
        self.assertEqual(hits('token = os.environ["ZENDESK_API_TOKEN"]', "a.py"), [])

    def test_app_manifest(self):
        manifest = json.dumps({"frameworkVersion": "2.0", "location": {}, "parameters": [
            {"name": "pw", "type": "password"}, {"name": "api_token", "type": "text", "secure": True},
            {"name": "oauth_token", "type": "text"}, {"name": "shop_key", "type": "text"}]}, indent=2)
        found = [(f.match, f.deadline, f.level) for f in zc.scan_manifest(manifest, "manifest.json")]
        self.assertEqual(found, [('setting "pw" type password', "already", "gone"),
                                 ('setting "api_token"', "2027-04-30", "check")])
        self.assertEqual(list(zc.scan_manifest('{"name": "web app", "parameters": [{"name": "pw", "type": '
                                               '"password"}]}', "manifest.json")), [])
        self.assertEqual(list(zc.scan_manifest("{not json", "manifest.json")), [])


class OutputTests(unittest.TestCase):
    def test_every_api_token_example_hits_and_every_oauth_example_is_clean(self):
        for client in sorted(os.listdir(EXAMPLE)):
            for variant in sorted(os.listdir(os.path.join(EXAMPLE, client))):
                found = zc.scan_path(os.path.join(EXAMPLE, client, variant))
                if variant == "oauth":
                    self.assertEqual(found, [], f"{client}/{variant}")
                else:
                    self.assertTrue(any(zc.fails(f, True) for f in found), f"{client}/{variant}")

    def test_example_covers_every_group(self):
        found = zc.scan_path(EXAMPLE)
        self.assertEqual({(f.deadline, f.level) for f in found}, {(d, lv) for d, lv, _ in zc.GROUPS})

    def test_text_output_and_exit_code(self):
        code, out = run([EXAMPLE])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("Already not working: 2 hit(s)\n"))
        self.assertIn("  ruby/api_token/zendesk.rb:6:3  config.token =  ->  config.access_token = <access token>\n", out)
        self.assertIn("2027-04-01, check by hand: refresh token flow: 1 hit(s)", out)
        self.assertNotRegex(out, r"days? (left|ago)")
        self.assertEqual(out.count("How to move:"), 1)
        self.assertEqual(out.count("client_credentials"), 1)

    def test_json(self):
        code, out = run([EXAMPLE, "--json"])
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(data["checked"], zc.DATA_CHECKED)
        self.assertEqual(set(data["findings"][0]), set(zc.Finding._fields))

    def test_clean_repo_and_fail_on_check(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "app.py", "print('hello')\n")
            self.assertEqual(run([root]), (0, run([root])[1]))
            self.assertIn("No Zendesk API token hits found", run([root])[1])
            write(root, ".env", "ZENDESK_TOKEN=x\n")
            self.assertEqual(run([root])[0], 0)
            self.assertEqual(run([root, "--fail-on-check"])[0], 1)

    def test_terminal_width_wraps_without_losing_words(self):
        f = zc.scan_text(ZD + 'auth = (f"{email}/token", t)', "src/very/long/path/sync.py")[0]
        lines = zc.hit_lines(f, 60)
        self.assertTrue(lines[1].lstrip().startswith("->"))
        self.assertTrue(all(len(x) <= 60 for x in lines if " " in x.strip()))
        self.assertEqual(" ".join(" ".join(lines).split()),
                         " ".join(f"{f.path}:{f.line}:{f.column} {f.match} -> {f.replacement}".split()))
        self.assertEqual(zc.hit_lines(f, None), [zc.hit_lines(f, None)[0]])

    def test_skips_vendor_dirs_and_itself(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "node_modules/node-zendesk/x.js", "// zendesk\nconst a = `${u}/token:${t}`;")
            write(root, "vendor/zendesk/zendesk_api_client_php/Auth.php", "<?php // zendesk\n$u . '/token';")
            with open(zc.__file__, encoding="utf-8") as fh:
                write(root, "zendesk_check.py", fh.read())
            self.assertEqual(zc.scan_path(root), [])

    def test_long_first_word_keeps_its_indent(self):
        f = zc.scan_text(ZD + 'auth = (f"{email}/token", t)', "python-zenpy/api_token/a_rather_long_file_name.py")[0]
        self.assertTrue(zc.hit_lines(f, 30)[0].startswith("  python-zenpy/"))

    def test_missing_path(self):
        self.assertEqual(run(["/no/such/path/zendesk"])[0], 2)


if __name__ == "__main__":
    unittest.main()
