"""Restricted GWay Remote MCP client for CSMS version evidence."""
import asyncio
import json
import re
import secrets
from datetime import timedelta

from fleet_contract import MissingEvidence, digest, identifier


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _version(reply, node, request_id):
    if reply.get("isError", False) is not False:
        raise PermissionError
    block, = reply["content"]
    if block["type"] != "text" or len(block["text"]) > 32768:
        raise ValueError
    job = json.loads(block["text"], object_pairs_hook=_unique)
    if job.get("request_id") != request_id or job.get("node") != node:
        raise ValueError
    if job.get("status") in ("dispatched", "queued", "running", "timed_out"):
        raise TimeoutError
    if (type(job["schema"]) is not int or job["schema"] != 1
            or job["status"] != "succeeded" or job["truncated"] is not False
            or job.get("result_available", True) is not True
            or job.get("cursor") not in (None, "")
            or type(job["exit_code"]) is not int or job["exit_code"] != 0
            or job["stderr"] != "" or len(job["stdout"].encode()) > 16384):
        raise ValueError
    lines = job["stdout"].splitlines()
    prefix = "RFID charger local list version: "
    if (not lines[0].startswith(prefix)
            or any(line.startswith(prefix) for line in lines[1:])):
        raise ValueError
    number = lines[0][len(prefix):]
    if not re.fullmatch("[0-9]{1,10}", number):
        raise ValueError
    return int(number)


def mcp_transport(session, loop):
    """Adapt an authenticated MCP ClientSession on a separate running loop."""
    def call_tool(name, arguments, *, timeout):
        future = asyncio.run_coroutine_threadsafe(
            session.call_tool(name, arguments=arguments, read_timeout_seconds=timeout),
            loop,
        )
        try:
            return future.result(timeout=timeout.total_seconds()).model_dump(
                mode="json", by_alias=True)
        except TimeoutError:
            future.cancel()
            raise
    return call_tool


class VersionRemote:
    """Host supplies a synchronous, authenticated MCP tools/call transport.

    Bind a single principal per instance. call_tool takes name, arguments
    and a hard transport deadline and returns the decoded MCP result dict.
    """

    def __init__(self, principal, chargers, call_tool):
        if not identifier(principal) or type(chargers) is not dict:
            raise ValueError("invalid binding")
        for node, cp in chargers.items():
            if (not identifier(node) or not re.fullmatch("gway-[0-9]{3,}", node)
                    or type(cp) is not str
                    or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,47}", cp)):
                raise ValueError("invalid target")
        self._principal = principal
        self._chargers = chargers.copy()
        self._call = call_tool

    def version(self, principal, node, *, timeout=5):
        if (principal != self._principal or node not in self._chargers
                or type(timeout) is not int or not 1 <= timeout <= 5):
            raise PermissionError
        request_id = secrets.token_hex(16)
        args = {"node": node, "request_id": request_id,
                "command": "ocpp-csms rfid version --cp " + self._chargers[node],
                "wait_seconds": timeout}
        try:
            reply = self._call("node_exec", args, timeout=timedelta(seconds=timeout))
            return _version(reply, node, request_id)
        except (TimeoutError, ConnectionError):
            raise TimeoutError from None
        except PermissionError:
            raise PermissionError from None
        except Exception:
            raise ValueError("invalid Remote result") from None

    def read(self, principal, node, desired, *, timeout):
        if not digest(desired):
            raise ValueError("invalid reference")
        self.version(principal, node, timeout=timeout)
        raise MissingEvidence

    def apply_once(self, principal, plan, *, timeout):
        raise PermissionError("conditional export unavailable")
