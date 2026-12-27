import asyncio
import json
import unittest
from datetime import timedelta
from unittest.mock import AsyncMock, Mock

from fleet_contract import Fleet
from fleet_remote import VersionRemote, mcp_transport


NODE = "gway-999999"
DESIRED = "3" * 64


def reply(args, **changes):
    job = dict(schema=1, node=args["node"], request_id=args["request_id"],
               status="succeeded", truncated=False, cursor=None, exit_code=0,
               stdout="RFID charger local list version: 12\n", stderr="")
    job.update(changes)
    return {"content": [{"type": "text", "text": json.dumps(job)}]}


class Client(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_entry(self):
        async def invoke(name, *, arguments, read_timeout_seconds):
            self.assertEqual(name, "node_exec")
            self.assertEqual(read_timeout_seconds, timedelta(seconds=5))
            self.assertRegex(arguments["request_id"], "^[0-9a-f]{32}$")
            self.assertEqual(arguments, dict(node=NODE, wait_seconds=5,
                             command="ocpp-csms rfid version --cp synthetic-1",
                             request_id=arguments["request_id"]))
            return Mock(model_dump=Mock(return_value=reply(arguments)))

        session = Mock(call_tool=AsyncMock(side_effect=invoke))
        remote = VersionRemote("operator", {NODE: "synthetic-1"},
                               mcp_transport(session, asyncio.get_running_loop()))
        version = await asyncio.to_thread(remote.version, "operator", NODE)
        self.assertEqual(version, 12)
        session.call_tool.assert_awaited_once()


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.send = Mock(side_effect=lambda name, args, **kw: reply(args))
        self.remote = VersionRemote("operator", {NODE: "synthetic"}, self.send)
        self.call = Fleet(self.remote, [NODE], lambda *args: True).call

    def test_version_never_certifies_a_plan(self):
        self.assertEqual(self.call("operator", "rfid_plan", [NODE], DESIRED),
                         {NODE: "unsupported"})
        with self.assertRaises(PermissionError):
            self.remote.apply_once("operator", None, timeout=5)
        self.send.assert_called_once()

    def test_bad_binding(self):
        for cp in ("--help", "a b", "x;echo", "x\n", "$(id)", ""):
            with self.assertRaises(ValueError):
                VersionRemote("operator", {NODE: cp}, self.send)
        for user, node in (("other", NODE), ("operator", "gway-888888")):
            with self.assertRaises(PermissionError):
                self.remote.version(user, node)
        self.send.assert_not_called()

    def test_bad_receipts(self):
        for patch in (dict(node="other"), dict(request_id="x"), dict(schema=True),
                      dict(exit_code=False), dict(cursor="1"), dict(truncated=True),
                      dict(stdout="sensitive"), dict(stderr="sensitive"),
                      dict(status="failed"), dict(result_available=False)):
            with self.subTest(patch=patch):
                self.send.side_effect = lambda name, args, **kw: reply(args, **patch)
                self.assertEqual(self.call("operator", "rfid_plan", [NODE], DESIRED),
                                 {NODE: "rejected"})

    def test_no_retry(self):
        self.send.side_effect = lambda name, args, **kw: reply(args, status="dispatched")
        self.assertEqual(self.call("operator", "rfid_plan", [NODE], DESIRED),
                         {NODE: "unreachable"})
        self.send.assert_called_once()


    def test_denial(self):
        self.send.side_effect = None
        self.send.return_value = {"isError": True, "content": []}
        self.assertEqual(self.call("operator", "rfid_plan", [NODE], DESIRED),
                         {NODE: "rejected"})
        self.send.assert_called_once()
