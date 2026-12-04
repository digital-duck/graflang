"""RUN with `executor: mcp`: a tool on an MCP server, through dd-mcp. The server is tests/mcp_demo_server.py over stdio."""
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

from graphlang.grafr.capabilities import node_context
from graphlang.grafr.run_node import RunError, check_run
from graphlang.grafr.runtime import GraphLangRuntime
from graphlang.grafr.solve_backend import code_keys_in
from graphlang.grafr.topology import check

pytestmark = pytest.mark.skipif(find_spec("dd_mcp") is None, reason="needs graflang[mcp]")

SERVER = {"command": sys.executable, "args": [str(Path(__file__).parent / "mcp_demo_server.py")]}


def graph(tool, out_type="INTEGER", extra=None, ports=("trigger", "complete", "in_numbers", "out_total"), edges=(), server=None):
    cfg = {"executor": "mcp", "mcp": {"server": server or SERVER, "tool": tool}, "out_type": out_type, "timeout": 20, **(extra or {})}
    return {"version": "1.0-graph", "_source_dir": ".", "resources": {},
            "workflow": {"name": "t", "inputs": [{"name": "numbers", "type": "TEXT"}], "outputs": [{"name": "total", "type": "JSON"}]},
            "nodes": [{"id": "s", "type": "INPUT", "ports": ["entry", "out_numbers"]},
                      {"id": "r", "type": "RUN", "config": cfg, "ports": list(ports)},
                      {"id": "o", "type": "OUTPUT", "ports": ["trigger", "in_total"]}],
            "edges": [{"source": "s.entry", "target": "r.trigger", "type": "triggers"},
                      {"source": "s.out_numbers", "target": "r.in_numbers", "type": "binds"},
                      {"source": "r.out_total", "target": "o.in_total", "type": "binds"},
                      {"source": "r.complete", "target": "o.trigger", "type": "triggers"}, *edges]}


def run(g, numbers="1,2,3"):
    return GraphLangRuntime(g, verbose=False).execute({"numbers": numbers})


def test_inputs_are_the_tool_arguments_and_structured_output_is_the_value():
    g = graph("total")
    assert check(g)[0] == []
    assert run(g, "1,2,3,4") == {"total": 10}


def test_an_object_answer_stays_json_and_a_text_answer_stays_text():
    assert run(graph("stats", out_type="JSON"), "2,3") == {"total": {"count": 2, "sum": 5}}
    assert run(graph("shout", out_type="TEXT"), "a,b") == {"total": "A,B"}


def test_a_tool_error_fails_the_node_and_can_be_routed():
    with pytest.raises(RunError, match="cannot add") as info:
        run(graph("refuse"))
    assert info.value.code == "tool_error" and info.value.retryable is False
    routed = graph("refuse", ports=("trigger", "complete", "error", "in_numbers", "out_total", "out_error"),
                   extra={"on_error": "route"}, edges=[{"source": "r.error", "target": "o.trigger", "type": "triggers"}])
    rt = GraphLangRuntime(routed, verbose=False)
    rt.execute({"numbers": "x"})
    assert ("r", "error") in rt.emitted and "cannot add" in rt.values[("r", "out_error")]


def test_a_timeout_is_retryable():
    with pytest.raises(RunError) as info:
        run(graph("slow", out_type="TEXT", extra={"timeout": 1}))
    assert info.value.retryable is True and info.value.code == "timeout"


def test_an_unknown_tool_and_a_server_that_will_not_start_are_permanent():
    with pytest.raises(RunError, match="has no tool 'nope'") as info:
        run(graph("nope"))
    assert info.value.retryable is False
    with pytest.raises(RunError, match="failed to start") as info:
        run(graph("total", server={"command": "/no/such/mcp-server"}))
    assert info.value.retryable is False


def test_nodes_with_the_same_server_share_one_process_for_the_run():
    g = graph("calls", out_type="INTEGER")
    g["nodes"].insert(2, {"id": "r2", "type": "RUN", "ports": ["trigger", "complete", "out_n"],
                          "config": {"executor": "mcp", "mcp": {"server": SERVER, "tool": "calls"}, "out_type": "INTEGER"}})
    g["edges"] = [e for e in g["edges"] if e["target"] != "r.trigger"] + [
        {"source": "s.entry", "target": "r2.trigger", "type": "triggers"},
        {"source": "r2.complete", "target": "r.trigger", "type": "triggers"}]
    rt = GraphLangRuntime(g, verbose=False)
    assert rt.execute({"numbers": "1"}) == {"total": 2}             # the second call on the same server process
    assert rt.mcp._client is None                                    # closed when the run ended


def test_a_url_server_must_be_in_allow_hosts_before_anything_is_sent():
    g = graph("total", server={"url": "https://tools.example.com/mcp"})
    assert any("needs `allow_hosts`" in m for m in check(g)[0])
    g = graph("total", server={"url": "https://tools.example.com/mcp"}, extra={"allow_hosts": ["other.example.com"]})
    assert any("not in allow_hosts" in m for m in check(g)[0])
    with pytest.raises(ValueError, match="not in allow_hosts"):
        run(g)


@pytest.mark.parametrize("mcp, fragment", [
    (None, "needs `mcp: {server"),
    ({"server": SERVER}, "needs `mcp.tool`"),
    ({"tool": "total"}, "needs `mcp.server`"),
    ({"server": {}, "tool": "total"}, "exactly one of `command`"),
    ({"server": {"command": "x", "url": "http://a/mcp"}, "tool": "total"}, "exactly one of `command`"),
    ({"server": {"url": "ftp://a/mcp"}, "tool": "total"}, "http or https URL"),
    ({"server": {"type": "sse", "url": "http://a/mcp"}, "tool": "total"}, "sse is not supported"),
    ({"server": SERVER, "tool": "total", "args": {}}, "only `server` and `tool`"),
])
def test_validate_reports_bad_mcp_config(mcp, fragment):
    cfg = {"executor": "mcp", **({"mcp": mcp} if mcp is not None else {})}
    node = {"id": "r", "type": "RUN", "config": cfg, "ports": ["trigger", "complete", "out_total"]}
    assert any(fragment in m for m in check_run(node, Path("."))[0])


def test_policies_see_the_executor_host_and_tool_and_a_delta_may_not_change_them():
    node = {"id": "r", "type": "RUN", "ports": [], "config": {"executor": "mcp", "allow_hosts": ["tools.example.com"],
                                                             "mcp": {"server": {"url": "https://tools.example.com/mcp"}, "tool": "search"}}}
    ctx = node_context(node)
    assert (ctx["executor"], ctx["host"], ctx["tool"]) == ("mcp", "tools.example.com", "search")
    assert node_context({"id": "h", "type": "RUN", "config": {"executor": "http", "url": "https://a.example/x"}})["tool"] == ""
    assert code_keys_in({"config": {"mcp": {"tool": "write_file"}}}) == ["mcp"]
