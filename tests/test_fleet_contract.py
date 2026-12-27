import unittest

from fleet_contract import Fleet, Plan, Snapshot


OLD = "1" * 64
NEW = "2" * 64


class FakeRemote:
    def __init__(self):
        self.writes = []
        self.reads = []
        self.states = {}

    def read(self, principal, node, desired, *, timeout):
        self.reads.append(node)
        if node == "offline":
            raise ConnectionError
        return self.states.get(node, Snapshot(node, 1, OLD, node != "busy"))

    def apply_once(self, principal, plan, *, timeout):
        node = plan.before.node
        self.writes.append(node)
        if node == "lost":
            raise TimeoutError("sensitive")
        result = Snapshot(node, 2, NEW, True)
        if node != "mismatch":
            self.states[node] = result
        return result


class Contract(unittest.TestCase):
    def setUp(self):
        self.remote = FakeRemote()
        self.nodes = ["good", "busy", "offline", "denied", "lost", "mismatch"]
        self.call = Fleet(self.remote, self.nodes,
                          lambda p, t, n, d, a: n != "denied").call

    def test_preview_apply_verify(self):
        plans = self.call("user", "rfid_plan", self.nodes + ["unknown"], NEW)
        self.assertEqual(self.remote.writes, [])
        self.assertEqual(self.remote.reads, ["good", "busy", "offline", "lost", "mismatch"])
        self.assertEqual(plans["offline"], "unreachable")
        for node in ("unknown", "busy", "denied"):
            self.assertEqual(plans[node], "rejected")
        self.assertIsInstance(plans["good"], Plan)
        result = self.call("user", "rfid_apply", self.nodes, NEW, approved=plans)
        self.assertEqual(result["good"], "verified")
        for node in ("lost", "mismatch"):
            self.assertEqual(result[node], "uncertain")
        self.assertEqual(self.call("user", "rfid_apply", ["good"], NEW,
                                   approved=plans)["good"], "unchanged")
        self.assertEqual(self.remote.writes, ["good", "lost", "mismatch"])

    def test_stale_or_wrong_target(self):
        plans = self.call("user", "rfid_plan", ["good"], NEW)
        plans["lost"] = plans["good"]
        self.remote.states["good"] = Snapshot("good", 2, OLD, True)
        self.assertEqual(self.call("user", "rfid_apply", ["good", "lost"], NEW,
                                   approved=plans), dict(good="rejected", lost="rejected"))
        self.assertFalse(self.remote.writes)

    def test_closed_catalog(self):
        for tool, nodes in [("shell", ["good"]), ("rfid_plan", []),
                            ("rfid_plan", ["good"] * 2), ("rfid_plan", ["*"])]:
            with self.assertRaises(ValueError):
                self.call("user", tool, nodes, NEW)
        self.assertFalse(self.remote.reads)
