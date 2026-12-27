import asyncio
import json
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from fleet_remote import VersionRemote, mcp_transport

server = FastMCP("isolated")


@server.tool()
def node_exec(node: str, command: str, request_id: str, wait_seconds: int) -> str:
    assert command == "ocpp-csms rfid version --cp synthetic"
    assert node == "gway-999999" and wait_seconds == 5
    return json.dumps(dict(schema=1, node=node, request_id=request_id,
                           status="succeeded", truncated=False, cursor=None,
                           exit_code=0, stdout="RFID charger local list version: 12\n",
                           stderr=""))


async def main():
    async with create_connected_server_and_client_session(server) as session:
        remote = VersionRemote("operator", {"gway-999999": "synthetic"},
                               mcp_transport(session, asyncio.get_running_loop()))
        assert await asyncio.to_thread(remote.version, "operator", "gway-999999") == 12
        print("MCP OK")


if __name__ == "__main__":
    asyncio.run(main())
