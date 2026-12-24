"""The server for the Model Context Protocol: old and new clients, wrong messages, and what the tools say."""
import json
import os
import subprocess
import sys

from helpers import REPO, TempCase

from frugly import mcp

META = {"_meta": {mcp.VERSION: mcp.NEW, "io.modelcontextprotocol/clientCapabilities": {}}}


class Server(TempCase):
    def setUp(self):
        super().setUp()
        self.put("money.py", "def round_cents(value):\n    return value\n")
        self.put("shop.py", "from money import round_cents\n\n\ndef pay():\n    return round_cents(3)\n")

    def ask(self, method, number=1, /, **params):
        return mcp.answer({"jsonrpc": "2.0", "id": number, "method": method, "params": params}, self.root)

    def text(self, name, /, **values):
        result = self.ask("tools/call", name=name, arguments=values)["result"]
        return result["isError"], result["content"][0]["text"]

    def test_an_older_client(self):
        for asked, given in (("2025-06-18", "2025-06-18"), ("2024-11-05", "2024-11-05"), ("1900-01-01", "2025-11-25")):
            result = self.ask("initialize", protocolVersion=asked, capabilities={}, clientInfo={"name": "x"})["result"]
            self.assertEqual(result["protocolVersion"], given)
            self.assertEqual(result["serverInfo"]["name"], "frugly")
        self.assertEqual(self.ask("ping")["result"], {})
        self.assertEqual(set(self.ask("tools/list")["result"]), {"tools"})
        self.assertIsNone(mcp.answer({"jsonrpc": "2.0", "method": "notifications/initialized"}, self.root))

    def test_a_newer_client(self):
        found = self.ask("server/discover", **META)["result"]
        self.assertEqual((found["resultType"], found["supportedVersions"][0], found["cacheScope"]),
                         ("complete", "2026-07-28", "public"))
        self.assertIn("ttlMs", self.ask("tools/list", **META)["result"])
        result = self.ask("tools/call", name="project_map", arguments={}, **META)["result"]
        self.assertEqual((result["resultType"], result["isError"]), ("complete", False))
        wrong = self.ask("tools/list", _meta={mcp.VERSION: "2031-01-01"})["error"]
        self.assertEqual((wrong["code"], wrong["data"]["requested"]), (-32022, "2031-01-01"))

    def test_wrong_messages(self):
        self.assertEqual(self.ask("resources/list")["error"]["code"], -32601)
        self.assertEqual(self.ask("tools/call", name="rm")["error"]["code"], -32602)
        self.assertEqual(mcp.answer([], self.root)["error"]["code"], -32600)
        self.assertEqual(self.text("find_code"), (True, "query is missing"))
        self.assertEqual(self.text("change_reach", name="x", depth=True, more=1),
                         (True, "depth must be of the type integer; more is unknown"))

    def test_the_tools(self):
        self.assertIn("called by 1: shop.py:5 (pay)", self.text("find_code", query="round_cents")[1])
        self.assertIn("shop.py: pay 4-5", self.text("change_reach", name="round_cents")[1])
        self.assertIn("round_cents", self.text("way_between", start="pay", goal="round_cents")[1])
        self.assertIn("2 files, 2 definitions", self.text("project_map")[1])
        failed, text = self.text("branch_reach", base="--output=x")
        self.assertTrue(failed)
        self.assertIn("--output=x", text)

    def test_they_are_small(self):
        self.assertLess(len(json.dumps(mcp.TOOLS)), 3200)  # each session of the assistant carries them

    def test_the_program(self):
        lines = [json.dumps({"jsonrpc": "2.0", "id": "a", "method": "tools/call", "params": {
            "name": "find_code", "arguments": {"query": "round_cents"}}}), "", "no json",
            json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled"})]
        done = subprocess.run([sys.executable, "-m", "frugly", "mcp", "--project", str(self.root)], cwd=self.dir,
                              input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=30,
                              env={**os.environ, "PYTHONPATH": str(REPO / "src"), "CLAUDE_PROJECT_DIR": "/"})
        first, second = map(json.loads, done.stdout.splitlines())
        self.assertEqual((first["id"], first["result"]["isError"], second["error"]["code"]), ("a", False, -32700))
