"""Tests for civicmetric zero-dependency MCP server (JSON-RPC 2.0 over stdio)."""

from __future__ import annotations

import json
import unittest

from civicmetric.mcp_server import handle_request


class TestMCPServer(unittest.TestCase):
    def test_initialize_and_tools_list(self) -> None:
        init = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertIsNotNone(init)
        self.assertEqual(init["result"]["serverInfo"]["name"], "civicmetric-mcp")

        listed = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tool_names = [t["name"] for t in listed["result"]["tools"]]
        self.assertIn("audit_fiscal_transactions", tool_names)
        self.assertIn("screen_pretender_packages", tool_names)
        self.assertIn("screen_pre_appointment", tool_names)
        self.assertIn("evaluate_wealth_lhkpn", tool_names)
        self.assertIn("resolve_indonesian_entities", tool_names)

    def test_tools_call_screen_pretender_and_entity_resolution(self) -> None:
        resp = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "screen_pretender_packages",
                    "arguments": {
                        "transactions": [
                            {
                                "tx_id": "MCP-1",
                                "institution": "Dinas PU",
                                "category": "jalan",
                                "amount": 197000000,
                                "hps_estimate": 198000000,
                                "submission_days": 2,
                                "procurement_method": "pengadaan_langsung",
                            },
                            {
                                "tx_id": "MCP-2",
                                "institution": "Dinas PU",
                                "category": "jalan",
                                "amount": 195000000,
                                "hps_estimate": 196000000,
                                "submission_days": 2,
                                "procurement_method": "pengadaan_langsung",
                            },
                        ]
                    },
                },
            }
        )
        self.assertFalse(resp["result"]["isError"])
        data = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(data["hold_count"], 2)

        ent_resp = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "resolve_indonesian_entities",
                    "arguments": {
                        "names": ["PT. Karya Mandiri Tbk", "PT KARYA MANDIRI"],
                        "entity_type": "company",
                    },
                },
            }
        )
        self.assertFalse(ent_resp["result"]["isError"])
        ent_data = json.loads(ent_resp["result"]["content"][0]["text"])
        mapping = ent_data["resolved_mapping"]["mapping"]
        self.assertEqual(len(set(mapping.values())), 1)


if __name__ == "__main__":
    unittest.main()
