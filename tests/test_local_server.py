"""本機版伺服器（tools/play_server.py）只聽自己的網頁：別的網站不能透過玩家的瀏覽器下指令或讀紀錄。"""

import http.client
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import helpers  # noqa: F401
import play_server

from holotcg import app


class LocalOnlyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), play_server.Handler)
        cls.port = cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)
        c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
        return c.getresponse()

    def test_other_websites_cannot_send_commands(self):
        with mock.patch.object(play_server.SERVER, "post", return_value={"ok": 1}) as post:
            for origin in ("https://example.com", "null", f"http://127.0.0.1:{self.port + 1}"):
                self.assertEqual(self.ask("POST", "/api/new", "{}", Origin=origin).status, 403, origin)
            post.assert_not_called()
            for origin in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
                host = origin.removeprefix("http://")
                self.assertEqual(self.ask("POST", "/api/new", "{}", Origin=origin, Host=host).status, 200, origin)

    def test_a_domain_pointed_at_this_computer_cannot_read_anything(self):
        """DNS rebinding：別人的網域指到 127.0.0.1 時，Host 是那個網域。"""
        for method, path in (("GET", "/api/history"), ("GET", "/"), ("POST", "/api/export")):
            self.assertEqual(self.ask(method, path, "{}", Host="evil.example").status, 403, path)

    def test_a_huge_or_broken_length_is_refused(self):
        for length in (str(10**12), "-1", "x"):
            self.assertEqual(self.ask("POST", "/api/new", None, Content_Length=length).status, 400, length)


class ChosenAiTest(unittest.TestCase):
    def test_only_the_offered_opponents(self):
        """「policy@路徑」是工具用的寫法，網頁送來的不能指定檔案。"""
        for name in ("policy@C:/x.npz", "policy@other", "nobody", 3):
            with mock.patch.object(app, "HumanGame") as game, self.assertRaises(ValueError):
                app.Server().new({"deck": "kaela", "ai_deck": "kaela", "ai": name})
            game.assert_not_called()


if __name__ == "__main__":
    unittest.main()
