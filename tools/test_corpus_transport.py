"""用内存响应测试两种平台，不建立网络连接。"""

import base64
from email.message import Message
import hashlib
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.response import addinfourl

import corpus_transport as transport


REV = "bad0" * 10
DATA = b"int read_adc(void);\n"


def metadata(**changes):
    item = {"type": "file", "encoding": "base64", "size": len(DATA),
            "content": base64.encodebytes(DATA).decode(),
            "sha": hashlib.sha1(b"blob %d\0" % len(DATA) + DATA, usedforsecurity=False).hexdigest()}
    item.update(changes)
    return item


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.responses = []
        for name, mock in (("urllib.request.getproxies", lambda: {}),
                           ("urllib.request.HTTPSHandler.https_open", self.respond)):
            hook = patch(name, mock)
            hook.start()
            self.addCleanup(hook.stop)
        wait = patch("corpus_transport.time.sleep")
        self.wait = wait.start()
        self.addCleanup(wait.stop)

    def respond(self, request):
        self.requests.append(request)
        status, payload, headers = self.responses.pop(0)
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        message = Message()
        for key, value in headers.items():
            message[key] = value
        response = addinfourl(BytesIO(body), message, request.full_url, status)
        response.msg = "simulated"
        return response

    def fetch(self, item, platform="github", path="src/main.c"):
        self.responses.append((200, item, {}))
        return transport.fetch_file(platform, "org/project", REV, path)

    def test_public_endpoints_and_pinned_commit(self):
        for platform, origin in transport.API.items():
            with self.subTest(platform=platform):
                self.responses.append((200, {"sha": REV}, {}))
                self.assertEqual(transport.resolve_revision(platform, "org/project", "release/v1"), REV)
                self.assertEqual(self.requests[-1].full_url, origin + "/org/project/commits/release%2Fv1")
                self.assertEqual(self.fetch(metadata(), platform, "src/温度 a.c"), DATA)
                req = self.requests[-1]
                self.assertEqual(req.full_url, origin + "/org/project/contents/src/%E6%B8%A9%E5%BA%A6%20a.c?ref=" + REV)
                self.assertFalse(req.has_header("Authorization"))
                self.assertEqual(req.timeout, transport.TIMEOUT_SECONDS)

    def test_validate_before_network(self):
        self.assertEqual(transport.resolve_revision("github", "x/y", REV.upper()), REV)
        for path in ("", "..", "a/../b", "./b", "/absolute", "a\\b", "%2e%2e/file",
                     "C:/b", "a//b", ".git/config", "NUL.c", "a\nb", "a?ref=b"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                transport.fetch_file("gitee", "x/y", REV, path)
        for host, repo, rev in (("github.com", "x/y", REV), ("github", "../x", REV),
                                ("gitee", "bad@evil/x", REV), ("github", "x/y", "main")):
            with self.assertRaises(ValueError):
                transport.fetch_file(host, repo, rev, "main.c")
        self.assertEqual(self.requests, [])

    def test_invalid_contents(self):
        for body in ([], b"bad-json", metadata(type="dir"), metadata(target="link"),
                     metadata(submodule_git_url="https://example.invalid"), metadata(path="other.c"),
                     metadata(sha="0" * 40), metadata(size=0), metadata(content="!"),
                     metadata(encoding="none", download_url="https://example.invalid")):
            with self.subTest(kind=type(body).__name__), self.assertRaises(ValueError):
                self.fetch(body)
        no_sha = metadata()
        no_sha.pop("sha")
        with self.assertRaises(ValueError):
            self.fetch(no_sha)

    def test_size_limits(self):
        with patch.object(transport, "MAX_RESPONSE_BYTES", 32), self.assertRaises(ValueError):
            self.fetch(metadata())
        with patch.object(transport, "MAX_FILE_BYTES", len(DATA) - 1), self.assertRaises(ValueError):
            self.fetch(metadata())

    def test_redirect_rate_limit_and_auth_never_retried(self):
        for status in [301, 302, 307, 308, 401, 403, 404, 429, 503]:
            headers = {"Location": "https://example.invalid/?private", "Retry-After": "60"}
            self.responses.append((status, b"private response", headers))
            with self.subTest(status=status), self.assertRaises(OSError) as caught:
                transport.fetch_file("github", "x/y", REV, "main.c")
            self.assertNotIn("private", str(caught.exception))
            self.assertNotIn(REV, str(caught.exception))
        self.wait.assert_not_called()
        self.assertEqual(len(self.requests), 9)

    def test_one_retry_for_gateway_error(self):
        self.responses.append((502, b"bad gateway", {}))
        self.assertEqual(self.fetch(metadata()), DATA)
        self.wait.assert_called_once_with(1)
        self.responses.extend([(504, b"timeout", {})] * 2)
        with self.assertRaises(OSError):
            transport.fetch_file("github", "x/y", REV, "main.c")
        self.assertEqual(len(self.requests), 4)


if __name__ == "__main__":
    unittest.main()
