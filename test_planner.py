import os
import unittest
from unittest.mock import patch
import httpx
from agents import route_incident


class PlannerTests(unittest.TestCase):
    def test_provider_selects_only_allowed_tools(self):
        for provider, response in [
            ("openai", {"choices":[{"message":{"content":"reconciliation"}}]}),
            ("anthropic", {"content":[{"type":"text","text":"reconciliation"}]})
        ]:
            reply = httpx.Response(200, request=httpx.Request("POST","https://example.test"), json=response)
            with self.subTest(provider=provider), patch.dict(os.environ,{
                    "PLANNER":provider, f"{provider.upper()}_MODEL":"test", f"{provider.upper()}_API_KEY":"test"
                    }), patch("agents.httpx.post", return_value=reply):
                self.assertEqual(route_incident("Compare totals"), ["reconciliation","delivery"])

    def test_rejects_unknown_tool(self):
        reply = httpx.Response(200,request=httpx.Request("POST","https://example.test"),
                               json={"content":[{"type":"text","text":"unknown"}]})
        with patch.dict(os.environ,{"PLANNER":"anthropic","ANTHROPIC_MODEL":"test","ANTHROPIC_API_KEY":"test"}), patch(
                "agents.httpx.post",return_value=reply), self.assertRaises(ValueError):
            route_incident("Check the feed")
