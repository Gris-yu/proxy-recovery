import json

import pytest

pytest.importorskip("mcp")
from proxy_recovery.errors import RecoveryError
from proxy_recovery.mcp_server import build_server, scoped


def test_no_path_escape(tmp_path):
    with pytest.raises(RecoveryError, match="UNSAFE_PATH"):
        scoped(tmp_path, "../secret")
    with pytest.raises(RecoveryError, match="UNSAFE_PATH"):
        scoped(tmp_path, str(tmp_path.resolve()))


async def test_tools_share_core_and_default_read_only(recovery, tmp_path):
    payload, _, _, _ = recovery
    server = build_server(tmp_path, [])
    tools = await server.list_tools()
    assert {t.name for t in tools} >= {"verify_backup", "create_recovery_plan", "apply_plan", "get_job"}
    _, content = await server.call_tool("verify_backup", {"bundle_name": "snapshot.prb"})
    assert content["ok"]
    assert payload.identity.password not in json.dumps(content)
    _, plan = await server.call_tool(
        "create_recovery_plan", {"bundle_name": "snapshot.prb", "host_name": "host.json"}
    )
    assert plan["ok"]
    _, denied = await server.call_tool(
        "apply_plan",
        {"bundle_name": "snapshot.prb", "host_name": "host.json", "plan_file": plan["result"]["plan_file"]},
    )
    assert denied["error"]["code"] == "WRITE_NOT_AUTHORIZED"


async def test_mcp_denies_escape(tmp_path):
    server = build_server(tmp_path, [])
    _, result = await server.call_tool("verify_backup", {"bundle_name": "../private.prb"})
    assert result["error"]["code"] == "UNSAFE_PATH"


async def test_write_grant_invalidated_by_host_change(recovery, tmp_path):
    from proxy_recovery.storage import canonical, load_json

    _, _, _, host_file = recovery
    server = build_server(tmp_path, ["host.json"])
    value = load_json(host_file)
    value["ports"] = {"hysteria2": 24445}
    host_file.write_bytes(canonical(value))
    _, result = await server.call_tool(
        "apply_plan", {"bundle_name": "snapshot.prb", "host_name": "host.json", "plan_file": "absent.json"}
    )
    assert result["error"]["code"] == "WRITE_NOT_AUTHORIZED"


async def test_actual_stdio_session(recovery, tmp_path):
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "proxy_recovery.cli", "mcp", "serve", "--workspace", str(tmp_path)],
    )
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert "verify_backup" in {t.name for t in tools.tools}
            result = await session.call_tool("verify_backup", {"bundle_name": "snapshot.prb"})
            assert result.structuredContent["ok"]
            assert result.structuredContent["result"]["service"] == "test-proxy"
