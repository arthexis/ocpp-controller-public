"""Offline fleet contract. No provider registration or production transport."""
from dataclasses import dataclass
import re
from typing import Protocol


@dataclass(frozen=True)
class Snapshot:
    node: str
    version: int
    digest: str
    ready: bool  # CSMS attests policy, charger evidence and transaction safety


@dataclass(frozen=True)
class Plan:
    before: Snapshot
    desired: str  # sensitive content address resolved and validated by CSMS


class MissingEvidence(Exception):
    """A version alone cannot establish the current list or safe state."""


class Remote(Protocol):
    """Trusted port. Enforce deadlines, authenticated scope and no retries."""

    def read(self, principal: str, node: str, desired: str, *,
             timeout: int) -> Snapshot: ...

    def apply_once(self, principal: str, plan: Plan, *, timeout: int) -> Snapshot:
        """Atomically consume approval and revalidate preconditions locally."""
        ...


def identifier(value):
    return type(value) is str and re.fullmatch("[a-z][a-z0-9-]{0,47}", value)


def digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def valid(state, node):
    return (type(state) is Snapshot and state.node == node
            and type(state.version) is int and state.version >= 0
            and digest(state.digest) and state.ready is True)


class Fleet:
    """Construct once per authenticated call with host-owned grants and plans."""

    def __init__(self, remote: Remote, registry, authorize):
        if isinstance(registry, (str, bytes)):
            raise ValueError("invalid registry")
        self.nodes = tuple(registry)
        if (not all(map(identifier, self.nodes))
                or len(set(self.nodes)) != len(self.nodes)):
            raise ValueError("invalid registry")
        self.remote = remote
        self.authorize = authorize

    def call(self, principal, tool, targets, desired, *, approved=None):
        if (not identifier(principal) or tool not in ("rfid_plan", "rfid_apply")
                or type(targets) is not list or not 1 <= len(targets) <= 16
                or not all(map(identifier, targets)) or len(set(targets)) != len(targets)
                or not digest(desired)
                or (tool == "rfid_plan" and approved is not None)
                or (tool == "rfid_apply" and type(approved) is not dict)):
            raise ValueError("invalid request")
        return {node: self._one(principal, tool, node, desired, approved)
                for node in tuple(targets)}

    def _one(self, principal, tool, node, desired, approved):
        dispatched = False
        try:
            if node not in self.nodes:
                return "rejected"
            prior = None if approved is None else approved.get(node)
            if approved is not None and (type(prior) is not Plan
                                         or not valid(prior.before, node)
                                         or prior.desired != desired):
                return "rejected"
            if self.authorize(principal, tool, node, desired, prior) is not True:
                return "rejected"
            before = self.remote.read(principal, node, desired, timeout=5)
            if not valid(before, node):
                return "rejected"
            if before.digest == desired:
                return "unchanged"
            plan = Plan(before, desired)
            if approved is None:
                return plan
            if prior != plan:
                return "rejected"
            dispatched = True
            receipt = self.remote.apply_once(principal, plan, timeout=10)
            if (not valid(receipt, node) or receipt.digest != desired
                    or receipt.version == before.version):
                return "uncertain"
            after = self.remote.read(principal, node, desired, timeout=5)
            return "verified" if valid(after, node) and after == receipt else "uncertain"
        except MissingEvidence:
            return "uncertain" if dispatched else "unsupported"
        except PermissionError:
            return "uncertain" if dispatched else "rejected"
        except (TimeoutError, ConnectionError):
            return "uncertain" if dispatched else "unreachable"
        except Exception:
            return "uncertain" if dispatched else "rejected"
