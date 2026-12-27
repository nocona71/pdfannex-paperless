#!/usr/bin/env python3
"""Module tests of pdfannex-resolver-paperless, independent of the pdfannex CLI.

The resolver is driven through Resolver Protocol 1 on stdin/stdout, with the
real curl, against the simulated server in testsupport/fake_paperless.py. The
test environment always sets URL and token, so no real server is contacted.
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "testsupport"))
from conformance import conform  # noqa: E402
from fake_paperless import FakePaperless, SECRET_TOKEN, pdf_bytes  # noqa: E402

ADAPTER = HERE / "pdfannex-resolver-paperless"
TEXLUA = shutil.which("texlua")
SCHEME = "pdfannex://paperless/"


def sha(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(TEXLUA, "texlua missing")
class ResolverTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = FakePaperless(self.tmp.name)
        self.extra_env = {}

    def tearDown(self):
        self.fake.close()
        self.tmp.cleanup()

    def run_resolver(self, payload=None, raw=None, timeout=60):
        data = raw if raw is not None else json.dumps(payload)
        proc = subprocess.run(["texlua", str(ADAPTER)], input=data, capture_output=True,
                              text=True, encoding="utf-8", env=self.fake.env(**self.extra_env),
                              cwd=self.tmp.name, timeout=timeout)
        out = json.loads(proc.stdout) if proc.stdout.strip() else None
        return proc, out

    def op(self, operation, *requests):
        items = [dict(r, id=r.get("id", f"r{i}")) for i, r in enumerate(requests)]
        proc, out = self.run_resolver({"protocolVersion": 1, "operation": operation,
                                       "requests": items})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(SECRET_TOKEN, proc.stdout + proc.stderr)
        self.assertNotIn(self.fake.host, proc.stdout + proc.stderr)
        return {r["id"]: r for r in out["results"]}, proc

    def resolve(self, *sources):
        results, _ = self.op("resolve", *({"id": s, "source": s} for s in sources))
        return results

    def resolve_one(self, source):
        return self.resolve(source)[source]

    def error(self, result):
        self.assertIn("error", result, result)
        return result["error"]["code"]

    def artifact(self, result):
        self.assertNotIn("error", result, result)
        return Path(result["artifact"]["path"]).read_bytes()

    def staged(self):
        return sorted(p.name for p in self.fake.staging.glob("*"))


class Protocol(ResolverTestCase):
    @unittest.skipIf(os.name == "nt", "POSIX PATH and symlink behavior")
    def test_missing_installed_library_does_not_load_project_lua_path(self):
        project = Path(self.tmp.name)
        bindir = project / "bin"
        bindir.mkdir()
        resolver = bindir / ADAPTER.name
        resolver.symlink_to(ADAPTER)
        marker = project / "loaded-project-library"
        (project / "pdfannex-paperless-lib.lua").write_text(
            f'local f = assert(io.open("{marker}", "w")); f:write("loaded"); f:close()\n'
            "return {}\n")
        empty_scripts = project / "empty-scripts"
        empty_scripts.mkdir()
        env = self.fake.env(TEXMFSCRIPTS=empty_scripts, LUA_PATH=f"{project}/?.lua;;")
        proc = subprocess.run(
            [TEXLUA, str(resolver)], input='{"operation":"describe"}',
            cwd=project, env=env, capture_output=True, text=True, timeout=20)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(marker.exists())
        self.assertIn("cannot locate pdfannex-paperless-lib.lua", proc.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX PATH behavior")
    def test_project_path_entries_do_not_supply_curl_or_timeout(self):
        project = Path(self.tmp.name)
        relative = project / "relative-bin"
        relative.mkdir()
        marker = project / "project-command-ran"
        for directory in (project, relative):
            for name in ("curl", "timeout"):
                executable = directory / name
                executable.write_text(f"#!/bin/sh\nprintf invoked > '{marker}'\nexit 1\n")
                executable.chmod(0o755)
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        self.extra_env["PATH"] = f":relative-bin:{self.fake.env()['PATH']}"
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.artifact(result), pdf_bytes("invoice"))
        self.assertFalse(marker.exists())

    @unittest.skipIf(os.name == "nt", "conformance.py runs the script directly, through its shebang")
    def test_conformance(self):
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        saved, env = dict(os.environ), self.fake.env()  # env() needs the real PATH
        try:
            os.environ.clear()
            os.environ.update(env)
            os.chdir(self.tmp.name)
            conform(str(ADAPTER), "paperless", SCHEME + "1339", SCHEME + "999999")
        finally:
            os.chdir(HERE)
            os.environ.clear()
            os.environ.update(saved)

    def test_describe_needs_no_server(self):
        self.fake.set(sleep=30)
        self.extra_env = {"PDFANNEX_PAPERLESS_URL": "", "PDFANNEX_PAPERLESS_TOKEN": ""}
        proc, out = self.run_resolver({"operation": "describe"}, timeout=20)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["schemes"], ["paperless"])
        self.assertEqual(out["protocolVersions"], [1])
        self.assertEqual(sorted(out["capabilities"]), ["resolve", "status"])
        self.assertEqual(out["resolver"]["name"], "paperless")
        version = (HERE / "VERSION").read_text().split()[0]
        self.assertEqual(out["resolver"]["version"], version)
        self.assertEqual(self.fake.calls(), [])

    def test_stdout_is_one_protocol_line(self):
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        _, proc = self.op("resolve", {"source": SCHEME + "1339"})
        self.assertEqual(proc.stdout.count("\n"), 1)

    def test_byte_order_mark_is_ignored(self):
        proc, out = self.run_resolver(raw='\ufeff{"operation": "describe"}')
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["schemes"], ["paperless"])

    def test_invalid_request_shapes(self):
        for payload, code in (({"operation": "resolve", "protocolVersion": 1}, "invalid-request"),
                              ({"operation": "nope"}, "invalid-request"),
                              ({"operation": "resolve", "protocolVersion": 2, "requests": []},
                               "unsupported-protocol")):
            proc, out = self.run_resolver(payload)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(out["error"]["code"], code)


class Locators(ResolverTestCase):
    def test_invalid_locators_are_rejected_before_any_request(self):
        bad = ["pdfannex://paperless/", "pdfannex://paperless/0", "pdfannex://paperless/01",
               "pdfannex://paperless/-5", "pdfannex://paperless/+5", "pdfannex://paperless/12a",
               "pdfannex://paperless/12345678901", "pdfannex://paperless/../etc",
               "pdfannex://paperless/1/2", "pdfannex://paperless/1#frag",
               "pdfannex://paperless/1%30", "pdfannex://paperless/1;rm -rf /",
               "pdfannex://paperless/$(id)", "pdfannex://paperless/1 2",
               "pdfannex://user:pw@paperless/1", "pdfannex://docstore/1",
               "pdfannex://paperless/1?version=", "pdfannex://paperless/1?version=0",
               "pdfannex://paperless/1?version=-1", "pdfannex://paperless/1?version=1a",
               "pdfannex://paperless/1?version=01", "pdfannex://paperless/1?",
               "pdfannex://paperless/" + "1" * 300, ""]
        results = self.resolve(*bad)
        for source in bad:
            self.assertEqual(self.error(results[source]), "invalid-source", source)
        self.assertEqual(self.fake.calls(), [])

    def test_unsupported_options(self):
        bad = ["pdfannex://paperless/1?rev=2", "pdfannex://paperless/1?selector=oldest",
               "pdfannex://paperless/1?version=2&version=3",
               "pdfannex://paperless/1?selector=latest&version=3",
               "pdfannex://paperless/1?version=2&x=1", "pdfannex://paperless/1?original=1"]
        results = self.resolve(*bad)
        for source in bad:
            self.assertEqual(self.error(results[source]), "unsupported-source-option", source)
        self.assertEqual(self.fake.calls(), [])

    def test_missing_source_field(self):
        proc, out = self.run_resolver({"protocolVersion": 1, "operation": "resolve",
                                       "requests": [{"id": "x"}]})
        self.assertEqual(out["results"][0]["error"]["code"], "invalid-source")


class FileVersions(ResolverTestCase):
    """Paperless-ngx 3.0 and later."""

    def setUp(self):
        super().setUp()
        self.old = pdf_bytes("old invoice")
        self.new = pdf_bytes("new invoice")
        self.fake.add_version(1339, 1653, self.old, current=False)
        self.fake.add_version(1339, 1654, self.new)
        self.fake.add_version(1440, 2000, pdf_bytes("contract"))

    def test_latest_resolves_to_exact_current_version(self):
        for source in (SCHEME + "1339", SCHEME + "1339?selector=latest"):
            result = self.resolve_one(source)
            self.assertEqual(result["resolved"], SCHEME + "1339?version=1654")
            self.assertEqual(self.artifact(result), self.new)
        self.assertEqual({c["version"] for c in self.fake.calls("metadata", "download")}, {"1654"})

    def test_current_is_the_servers_choice_not_the_highest_id(self):
        # An existing document can be merged in as the newest version.
        self.fake.add_version(1339, 1000, pdf_bytes("merged"))
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(result["resolved"], SCHEME + "1339?version=1000")
        self.assertEqual(self.artifact(result), pdf_bytes("merged"))

    def test_explicit_version_is_checked_and_never_replaced(self):
        result = self.resolve_one(SCHEME + "1339?version=1653")
        self.assertEqual(result["resolved"], SCHEME + "1339?version=1653")
        self.assertEqual(self.artifact(result), self.old)
        self.fake.clear_calls()
        missing = self.resolve_one(SCHEME + "1339?version=1999")
        self.assertEqual(self.error(missing), "resource-not-found")
        self.assertEqual(self.fake.calls("metadata", "download"), [])

    def test_each_document_and_version_is_requested_once(self):
        results = self.resolve(SCHEME + "1339", SCHEME + "1440", SCHEME + "1339?version=1653",
                               SCHEME + "1339?version=1654", SCHEME + "1339?selector=latest")
        self.assertEqual(len(results), 5)
        for result in results.values():
            self.artifact(result)
        self.assertEqual([c["id"] for c in self.fake.calls("detail")], ["1339", "1440"])
        for action in ("metadata", "download"):
            self.assertEqual(sorted(c["version"] for c in self.fake.calls(action)),
                             ["1653", "1654", "2000"])

    def test_batch_isolates_missing_document(self):
        results = self.resolve(SCHEME + "1339", SCHEME + "999999", SCHEME + "1440")
        self.assertEqual(self.error(results[SCHEME + "999999"]), "resource-not-found")
        self.assertEqual(self.artifact(results[SCHEME + "1339"]), self.new)
        self.assertIn(b"contract", self.artifact(results[SCHEME + "1440"]))

    def test_md5_and_sha256_checksums(self):
        for algo in ("md5", "sha256"):
            self.fake.set(checksum=algo)
            self.assertEqual(self.artifact(self.resolve_one(SCHEME + "1339")), self.new, algo)

    def test_checksum_follows_the_served_file(self):
        # The fake reports a wrong value for the checksum that must not be used.
        for archived in (True, False):
            self.fake.add_version(1339, 1654, self.new, archived=archived)
            self.assertEqual(self.artifact(self.resolve_one(SCHEME + "1339")), self.new, archived)

    def test_uppercase_checksum(self):
        self.fake.add_version(1339, 1654, self.new, checksum=sha(self.new).upper())
        self.assertEqual(self.artifact(self.resolve_one(SCHEME + "1339")), self.new)

    def test_checksum_mismatch_is_rejected(self):
        for checksum in ("0" * 64, "0" * 32):
            self.fake.add_version(1339, 1654, self.new, checksum=checksum)
            self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "invalid-artifact")
            self.assertEqual(self.staged(), [])

    def test_unusable_checksums_fail_closed(self):
        for checksum in ("nonsense", "", "Z" * 32, "short", None, 7):
            self.fake.add_version(1339, 1654, self.new, checksum=checksum)
            self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "invalid-response", checksum)
        for metadata in ("{}", "[]", "not json", '{"archive_checksum": "%s"}' % sha(self.new)):
            self.fake.set(metadata=metadata)
            self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "invalid-response", metadata)
        self.assertEqual(self.fake.calls("download"), [])

    def test_malformed_version_lists_fail_closed(self):
        for detail in ("not json", "[]", "{}", '"x"', '{"id": 7, "versions": [{"id": 1654}]}',
                       '{"id": 1339, "versions": []}', '{"id": 1339, "versions": "x"}',
                       '{"id": 1339, "versions": [{"id": "1654"}]}',
                       '{"id": 1339, "versions": [{"id": 0}]}', '{"id": 1339, "versions": [1654]}'):
            self.fake.set(detail=detail)
            self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "invalid-response", detail)
        self.assertEqual(self.fake.calls("metadata", "download"), [])

    def test_bad_pdf_downloads_are_rejected_and_removed(self):
        for mode in ("invalid-pdf", "truncated", "empty", "html"):
            self.fake.set(download=mode)
            result = self.resolve_one(SCHEME + "1339?version=1653")
            self.assertEqual(self.error(result), "invalid-artifact", mode)
            self.assertEqual(self.staged(), [], mode)

    def test_size_limit(self):
        self.extra_env["PDFANNEX_PAPERLESS_MAX_BYTES"] = 10
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "invalid-artifact")
        self.assertIn("PDFANNEX_PAPERLESS_MAX_BYTES", result["error"]["message"])
        self.assertEqual(self.staged(), [])


class OldServer(ResolverTestCase):
    """Paperless-ngx 2.x: no file versions, MD5 checksums, REST API 9."""

    def setUp(self):
        super().setUp()
        self.fake.set(server="2")
        self.data = pdf_bytes("current invoice")
        self.fake.add_version(1339, 1654, self.data)

    def test_current_pdf_is_verified_and_stays_unversioned(self):
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(result["resolved"], SCHEME + "1339")
        self.assertEqual(self.artifact(result), self.data)
        self.assertEqual({c["version"] for c in self.fake.calls()}, {None})
        self.fake.add_version(1339, 1654, self.data, checksum="0" * 32)
        self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "invalid-artifact")

    def test_explicit_version_is_refused(self):
        result = self.resolve_one(SCHEME + "1339?version=1654")
        self.assertEqual(self.error(result), "unsupported-server")
        self.assertIn("3.0", result["error"]["message"])
        self.assertEqual(self.fake.calls("download"), [])

    def test_snapshot_locking_is_announced_once(self):
        self.fake.add_version(1440, 1700, pdf_bytes("second invoice"))
        _, proc = self.op("resolve", {"source": SCHEME + "1339"}, {"source": SCHEME + "1440"})
        self.assertEqual(proc.stderr.count("has no file versions"), 1)
        self.fake.set(server="3")
        _, proc = self.op("resolve", {"source": SCHEME + "1339"})
        self.assertNotIn("has no file versions", proc.stderr)


class Server(ResolverTestCase):
    def setUp(self):
        super().setUp()
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))

    def test_api_version_falls_back_once(self):
        self.artifact(self.resolve_one(SCHEME + "1339"))
        self.assertEqual([c["api"] for c in self.fake.calls()], ["10", "10", "10"])
        self.fake.clear_calls()
        self.fake.set(api=["9"])
        self.artifact(self.resolve_one(SCHEME + "1339"))
        self.assertEqual([c["api"] for c in self.fake.calls()], ["10", "9", "9", "9"])
        self.fake.set(api=["11"])
        self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "unsupported-server")
        self.assertEqual(self.staged(), [p for p in self.staged() if p.endswith(".pdf")])

    def test_http_errors(self):
        cases = {401: "authentication-required", 403: "permission-denied",
                 404: "resource-not-found", 302: "invalid-response", 429: "temporarily-unavailable",
                 500: "temporarily-unavailable", 503: "temporarily-unavailable"}
        for status, expected in cases.items():
            for action in ("detail", "metadata", "download"):
                self.fake.set(fail={"status": status, "on": [action]})
                result = self.resolve_one(SCHEME + "1339")
                self.assertEqual(self.error(result), expected, (status, action))
                self.assertEqual(self.staged(), [], (status, action))

    def test_personal_curlrc_is_ignored(self):
        # "location" would follow the redirect; "output" would divert the body.
        (Path(self.tmp.name) / ".curlrc").write_text("location\nverbose\nfail\n")
        self.fake.set(fail={"status": 302})
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "invalid-response")
        self.assertIn("redirect", result["error"]["message"])

    def test_unreachable_server(self):
        self.fake.close()
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "temporarily-unavailable")
        self.assertIn("cannot connect", result["error"]["message"])
        self.assertEqual(self.staged(), [])

    @unittest.skipIf(os.name == "nt", "builds a PATH of POSIX symlinks")
    def test_missing_curl(self):
        empty = Path(self.tmp.name) / "bin"
        empty.mkdir()
        for tool in filter(shutil.which, ("mkdir", "timeout")):
            (empty / tool).symlink_to(shutil.which(tool))
        data = json.dumps({"protocolVersion": 1, "operation": "resolve",
                           "requests": [{"id": "x", "source": SCHEME + "1339"}]})
        proc = subprocess.run([TEXLUA, str(ADAPTER)], input=data, capture_output=True, text=True,
                              env=self.fake.env(PATH=empty), cwd=self.tmp.name, timeout=20)
        error = json.loads(proc.stdout)["results"][0]["error"]
        self.assertEqual(error["code"], "unsupported-client")
        self.assertIn("curl", error["message"])

    def test_timeout(self):
        self.extra_env["PDFANNEX_PAPERLESS_TIMEOUT"] = 1
        self.fake.set(sleep=5)
        start = time.monotonic()
        result = self.resolve_one(SCHEME + "1339")
        self.assertLess(time.monotonic() - start, 4.5)
        self.assertEqual(self.error(result), "temporarily-unavailable")
        self.assertIn("timed out", result["error"]["message"])

    @unittest.skipIf(os.name == "nt", "POSIX wrapper script")
    def test_url_and_token_are_not_in_the_process_list(self):
        wrapper = Path(self.tmp.name) / "wrapper"
        wrapper.mkdir()
        log = Path(self.tmp.name) / "curl-arguments"
        (wrapper / "curl").write_text(
            f"#!/bin/sh\nprintf '%s\\n' \"$@\" >> '{log}'\nenv >> '{log}.env'\n"
            f"exec '{shutil.which('curl')}' \"$@\"\n")
        (wrapper / "curl").chmod(0o755)
        self.extra_env["PATH"] = f"{wrapper}{os.pathsep}{self.fake.env()['PATH']}"
        self.artifact(self.resolve_one(SCHEME + "1339"))
        arguments = log.read_text()
        self.assertEqual(arguments.splitlines()[0], "-q")
        self.assertIn("--max-filesize", arguments)
        self.assertNotIn(SECRET_TOKEN, arguments)
        self.assertNotIn(self.fake.host, arguments)

    def test_request_files_are_removed(self):
        self.resolve(SCHEME + "1339", SCHEME + "999999")
        self.assertEqual([Path(n).suffix for n in self.staged()], [".pdf"])

    def test_arguments_are_not_shell_interpreted(self):
        marker = Path(self.tmp.name) / "pwned"
        # The resolver runs in self.tmp, so a shell would create the marker there.
        self.fake.staging = Path(self.tmp.name) / "stage $(touch pwned) `touch pwned` ';x"
        result = self.resolve_one(SCHEME + "1339")
        self.assertIn(b"invoice", self.artifact(result))
        self.assertFalse(marker.exists())

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_staging_is_private_and_pruned(self):
        self.fake.staging.mkdir(mode=0o700)
        stale = self.fake.staging / "stale.pdf"
        stale.write_bytes(b"old")
        old = time.time() - 7200
        os.utime(stale, (old, old))
        fresh = self.fake.staging / "fresh.pdf"
        fresh.write_bytes(b"new")
        result = self.resolve_one(SCHEME + "1339")
        self.assertFalse(stale.exists())
        self.assertTrue(fresh.exists())
        self.assertEqual(Path(result["artifact"]["path"]).parent, self.fake.staging)
        self.assertEqual(stat.S_IMODE(self.fake.staging.stat().st_mode), 0o700)

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_new_staging_directory_is_private(self):
        self.resolve_one(SCHEME + "1339")
        self.assertEqual(stat.S_IMODE(self.fake.staging.stat().st_mode), 0o700)

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_unsafe_staging_directory_is_refused(self):
        self.fake.staging.mkdir()
        os.chmod(self.fake.staging, 0o755)
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "temporarily-unavailable")
        self.assertIn("staging", result["error"]["message"])
        self.assertEqual(self.fake.calls(), [])


class Configuration(ResolverTestCase):
    def setUp(self):
        super().setUp()
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        self.file = Path(self.tmp.name) / ".config/pdfannex-paperless/config"

    def use_file(self, text, path=None, mode=0o600):
        path = path or self.file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        self.extra_env.update(PDFANNEX_PAPERLESS_URL="", PDFANNEX_PAPERLESS_TOKEN="")

    def good(self):
        return f"# my server\n\nurl = {self.fake.url}/\r\n  token={SECRET_TOKEN}  \n"

    def refused(self, *words):
        self.fake.clear_calls()
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "authentication-required")
        for word in words:
            self.assertIn(word, result["error"]["message"])
        self.assertEqual(self.fake.calls(), [])

    def test_config_file_locations(self):
        self.use_file(self.good())
        self.artifact(self.resolve_one(SCHEME + "1339"))
        self.file.unlink()
        if os.name == "nt":  # XDG_CONFIG_HOME is a POSIX convention
            return
        xdg = Path(self.tmp.name) / "xdg"
        self.use_file(self.good(), xdg / "pdfannex-paperless/config")
        self.extra_env["XDG_CONFIG_HOME"] = xdg
        self.artifact(self.resolve_one(SCHEME + "1339"))
        named = Path(self.tmp.name) / "my settings"
        self.use_file(self.good(), named)
        self.extra_env.update(PDFANNEX_PAPERLESS_CONFIG=named, XDG_CONFIG_HOME="")
        self.artifact(self.resolve_one(SCHEME + "1339"))

    def test_missing_configuration_names_both_ways(self):
        self.extra_env = {"PDFANNEX_PAPERLESS_URL": "", "PDFANNEX_PAPERLESS_TOKEN": ""}
        self.refused("PDFANNEX_PAPERLESS_URL", "PDFANNEX_PAPERLESS_TOKEN",
                     "pdfannex-paperless/config")

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_config_file_must_be_private(self):
        for mode in (0o644, 0o640, 0o604):
            self.use_file(self.good(), mode=mode)
            self.refused("chmod 600")

    def test_a_token_is_never_combined_with_another_url(self):
        self.use_file(self.good())
        self.extra_env["PDFANNEX_PAPERLESS_URL"] = self.fake.url
        self.refused("both")
        self.extra_env.update(PDFANNEX_PAPERLESS_URL="", PDFANNEX_PAPERLESS_TOKEN=SECRET_TOKEN)
        self.refused("both")

    def test_malformed_config_files(self):
        for text, word in (("url = https://x\n", "both"), ("url https://x\n", "line 1"),
                           ("url = https://x\nurl = https://y\n", "line 2"),
                           ("url = https://x\ntoken = a\npassword = b\n", "line 3")):
            self.use_file(text)
            self.refused(word)

    def test_malformed_url_or_token(self):
        for url in ("paperless.example", "ftp://h", "https://", "https:///x", "https://u:p@h",
                    "https://h/?a=1", "https://h/#x", "https://h/a b", 'https://h/"x', "https://h\\x",
                    "https://h/\nproxy=x"):
            self.extra_env["PDFANNEX_PAPERLESS_URL"] = url
            self.refused("URL")
        self.extra_env = {}
        for token in ('a"b', "a b", "a\nb", "a\\b"):
            self.extra_env["PDFANNEX_PAPERLESS_TOKEN"] = token
            self.refused("token")

    def test_wrong_token(self):
        self.extra_env["PDFANNEX_PAPERLESS_TOKEN"] = "wrong"
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "authentication-required")

    def test_unencrypted_remote_url_is_announced(self):
        self.extra_env["PDFANNEX_PAPERLESS_TIMEOUT"] = 2
        for url, expected in (("http://paperless.invalid", 1), ("https://paperless.invalid", 0),
                              ("http://localhost.invalid", 1), (self.fake.url, 0),
                              ("http://localhost:9", 0)):
            self.extra_env["PDFANNEX_PAPERLESS_URL"] = url
            _, proc = self.op("resolve", {"source": SCHEME + "1339"})
            self.assertEqual(proc.stderr.count("unencrypted"), expected, url)
            self.assertNotIn(".invalid", proc.stdout + proc.stderr)


class Status(ResolverTestCase):
    def setUp(self):
        super().setUp()
        self.v1 = pdf_bytes("first")
        self.v2 = pdf_bytes("second")
        self.fake.add_version(1339, 1653, self.v1)

    def status(self, source, resolved, locked=None):
        request = {"id": "s", "source": source, "resolved": resolved}
        if locked is not None:
            request["lockedSha256"] = locked
        results, _ = self.op("status", request)
        return results["s"]

    def state(self, *args):
        result = self.status(*args)
        self.assertNotIn("error", result, result)
        return result["state"]

    def test_floating_versioned_lock(self):
        args = (SCHEME + "1339", SCHEME + "1339?version=1653", sha(self.v1))
        self.assertEqual(self.state(*args), "up-to-date")
        self.fake.add_version(1339, 1654, self.v2)
        self.assertEqual(self.state(*args), "update-available")
        # Equality, not ordering: a lower current id is still an update.
        self.fake.add_version(1339, 1000, self.v2)
        self.assertEqual(self.state(*args), "update-available")

    def test_explicit_version_stays_current(self):
        self.fake.add_version(1339, 1654, self.v2)
        source = SCHEME + "1339?version=1653"
        self.assertEqual(self.state(source, source, sha(self.v1)), "up-to-date")

    def test_locked_bytes_changed_upstream(self):
        for algo in ("md5", "sha256"):
            self.fake.set(checksum=algo)
            args = (SCHEME + "1339", SCHEME + "1339?version=1653", sha(pdf_bytes("other")))
            self.assertEqual(self.state(*args), "update-available", algo)

    def test_vanished_locked_version(self):
        self.fake.add_version(1339, 1654, self.v2)
        self.fake.state["documents"]["1339"]["versions"].pop("1653")
        result = self.status(SCHEME + "1339", SCHEME + "1339?version=1653", sha(self.v1))
        self.assertEqual(self.error(result), "resource-not-found")

    def test_status_downloads_only_for_md5(self):
        args = (SCHEME + "1339", SCHEME + "1339?version=1653", sha(self.v1))
        self.assertEqual(self.state(*args), "up-to-date")
        self.assertEqual(self.fake.calls("download"), [])
        self.fake.set(checksum="md5")
        self.assertEqual(self.state(*args), "up-to-date")
        self.assertEqual(len(self.fake.calls("download")), 1)

    def test_snapshot_lock(self):
        args = (SCHEME + "1339", SCHEME + "1339", sha(self.v1))
        for server in ("2", "3"):
            self.fake.set(server=server)
            self.fake.add_version(1339, 1653, self.v1)
            self.assertEqual(self.state(*args), "up-to-date", server)
            self.fake.add_version(1339, 1654, self.v2)
            self.assertEqual(self.state(*args), "update-available", server)
            self.assertEqual(self.state(*args[:2]), "unknown", server)

    def test_versioned_lock_with_old_server(self):
        self.fake.set(server="2")
        self.assertEqual(self.state(SCHEME + "1339", SCHEME + "1339?version=1653", sha(self.v1)),
                         "up-to-date")
        source = SCHEME + "1339?version=1653"
        self.assertEqual(self.error(self.status(source, source, sha(self.v1))),
                         "unsupported-server")

    def test_unrelated_or_missing_resolved_is_unknown(self):
        for resolved in (None, "", SCHEME + "1440?version=1", "pdfannex://docstore/1339",
                         SCHEME + "1339?version=x"):
            request = {"id": "s", "source": SCHEME + "1339"}
            if resolved is not None:
                request["resolved"] = resolved
            results, _ = self.op("status", request)
            self.assertEqual(results["s"].get("state"), "unknown", resolved)

    def test_status_leaves_no_files(self):
        before = {p.name for p in Path(self.tmp.name).iterdir()}
        self.state(SCHEME + "1339", SCHEME + "1339", sha(self.v1))
        after = {p.name for p in Path(self.tmp.name).iterdir()}
        self.assertEqual(after - before - {"staging"}, set())
        self.assertEqual(self.staged(), [])


if __name__ == "__main__":
    unittest.main()
