from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import browser_mcp


class BrowserMcpTest(unittest.TestCase):
    def test_disappeared_tab_cannot_be_retargeted(self):
        client = browser_mcp.HerdrBrowser()
        instance = {"key": "one", "tabs": [{"id": 1, "title": "Example", "url": "https://example.org"}]}
        with patch.object(browser_mcp, "nearby", side_effect=[[instance], [], [instance]]):
            self.assertEqual(list(client.tabs({})), [1])
            self.assertEqual(client.tabs({}), {})
            self.assertEqual(list(client.tabs({})), [2])

    def test_rejects_unscoped_actions_and_unrelated_urls(self):
        client = browser_mcp.HerdrBrowser()
        with patch.object(browser_mcp, "browser_env", return_value={}), patch.object(client, "tabs", return_value={}):
            with self.assertRaisesRegex(ValueError, "tabId"):
                client.call("get_page_text", {"tabId": 9})
            with self.assertRaises(ValueError):
                client.call("tabs_create", {"url": "file:///etc/passwd"})
            with self.assertRaises(ValueError):
                client.call("javascript_tool", {})
