"""SOLVE backends in a running graph: `kernel` (a Python kernel) and `subprocess` (a black-box program), the checks `graf validate`
runs on them, and the rule that a MUTATE delta can never add or change what runs. The subprocess backend alone is covered in
test_solver_backend.py; the kernel tests need `pip install 'graflang[kernel]'`."""
import sys
import time
from importlib.util import find_spec
from pathlib import Path

import pytest

from graphlang.grafr.runtime import GraphLangRuntime
from graphlang.grafr.solve_backend import CODE_KEYS, SolveError, check_solve, code_keys_in
from graphlang.grafr.topology import check

ROOT = Path(__file__).parent.parent
needs_kernel = pytest.mark.skipif(find_spec("jupyter_client") is None or find_spec("ipykernel") is None,
                                  reason="needs graflang[kernel]")


def trig(a, b):
    return {"source": a, "target": b, "type": "triggers"}


def bind(a, b):
    return {"source": a, "target": b, "type": "binds"}


def build(steps, inputs=None):
    """start -> each SOLVE in turn -> end. `steps` are (id, config, extra ports); a workflow input is bound to every
    step that has an `in_<name>` port. The last step's `out_result` is the workflow's `result`."""
    inputs = inputs or {}
    nodes = [{"id": "start", "type": "INPUT", "ports": ["entry"] + [f"out_{n}" for n in inputs]},
             {"id": "end", "type": "OUTPUT", "ports": ["trigger", "exit", "in_result"]}]
    edges, previous = [], "start.entry"
    for sid, config, extra in steps:
        ports = ["trigger", "complete", "out_result"] + list(extra)
        nodes.append({"id": sid, "type": "SOLVE", "config": config, "ports": ports})
        edges.append(trig(previous, f"{sid}.trigger"))
        edges += [bind(f"start.out_{p[3:]}", f"{sid}.{p}") for p in ports if p.startswith("in_") and p[3:] in inputs]
        previous = f"{sid}.complete"
    edges += [trig(previous, "end.trigger"), bind(f"{steps[-1][0]}.out_result", "end.in_result")]
    return {"version": "1.0-graph",
            "workflow": {"name": "t", "inputs": [{"name": n, "type": "JSON"} for n in inputs],
                         "outputs": [{"name": "result", "type": "JSON"}]},
            "nodes": nodes, "edges": edges, "_source_dir": str(ROOT)}


def run(steps, inputs=None):
    runtime = GraphLangRuntime(build(steps, inputs), verbose=False)
    return runtime, runtime.execute(inputs or {})


PY = [sys.executable, "-I", "-c"]
SUM_SCRIPT = ("import json,sys; d=json.load(sys.stdin); t=sum(d['values']); "
              "print(json.dumps({'sum': t, 'equal': t == d['expected']}))")
KERNEL_SUM = {"backend": "kernel", "code": "total = sum(values)", "result": "{'sum': total, 'equal': total == expected}"}
SUBPROCESS_SUM = {"backend": "subprocess", "command": PY + [SUM_SCRIPT]}


# ---- running ------------------------------------------------------------------------------------------------------

@needs_kernel
def test_a_kernel_node_computes_over_bound_values_and_returns_json():
    _, out = run([("s", {"backend": "kernel", "code": "total = sum(values)", "result": "total", "out_type": "INTEGER"},
                   ["in_values"])], {"values": [1, 2, 3]})
    assert out == {"result": 6}


@needs_kernel
def test_input_in_a_kernel_node_fails_at_once_like_a_closed_stdin():
    """Nobody can type into a kernel node: `input()` raised after the node's whole timeout (60 s) before; now it is an EOFError a recipe can catch."""
    import time
    code = "try:\n    got = input('You: ')\nexcept EOFError:\n    got = 'exit'"
    started = time.monotonic()
    _, out = run([("s", {"backend": "kernel", "code": code, "result": "got"}, [])], {})
    assert out == {"result": "exit"} and time.monotonic() - started < 30


@needs_kernel
def test_the_same_graph_gives_the_same_result_with_either_backend():
    inputs = {"values": [1, 2, 3], "expected": 6}
    ports = ["in_values", "in_expected"]
    _, from_kernel = run([("s", KERNEL_SUM, ports)], inputs)
    _, from_subprocess = run([("s", SUBPROCESS_SUM, ports)], inputs)
    assert from_kernel == from_subprocess == {"result": {"sum": 6, "equal": True}}


@needs_kernel
def test_a_relative_path_in_a_kernel_is_the_graphs_folder_like_a_subprocess(tmp_path, monkeypatch):
    """A recipe reads `data/x.txt` wherever it was copied and wherever the process started (`backend: subprocess` already runs there)."""
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "x.txt").write_text("hello")
    monkeypatch.chdir(ROOT)                                                  # the process starts somewhere else
    read = {"backend": "kernel", "code": "import pathlib; text = pathlib.Path(path).read_text()", "result": "text"}
    graph = build([("s", read, ["in_path"])], {"path": "data/x.txt"})
    graph["_source_dir"] = str(tmp_path)
    assert GraphLangRuntime(graph, verbose=False).execute({"path": "data/x.txt"}) == {"result": "hello"}


@needs_kernel
def test_graphs_with_kernels_can_run_side_by_side_in_threads():
    """Kernels starting at the same moment must not take the same sockets (a chat page runs one graph per chatbot)."""
    from concurrent.futures import ThreadPoolExecutor
    step = [("s", {"backend": "kernel", "code": "total = sum(values)", "result": "total", "out_type": "INTEGER"}, ["in_values"])]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda k: run(step, {"values": [k, k, k]})[1], [1, 2, 3]))
    assert results == [{"result": 3}, {"result": 6}, {"result": 9}]


@needs_kernel
def test_bound_values_are_data_never_code():
    hostile = "'); __import__('os').system('touch /tmp/graflang-pwned'); ('"
    _, out = run([("s", {"backend": "kernel", "code": "shown = note", "result": "shown"}, ["in_note"])], {"note": hostile})
    assert out == {"result": hostile}
    assert not Path("/tmp/graflang-pwned").exists()


@needs_kernel
def test_an_exception_fails_the_run_or_routes_to_the_error_port():
    boom = {"backend": "kernel", "code": "1 / 0", "result": "1"}
    with pytest.raises(SolveError, match="ZeroDivisionError"):
        run([("s", boom, [])])
    routed = build([("s", {**boom, "on_error": "route"}, ["error", "out_error"])])
    routed["nodes"].append({"id": "caught", "type": "OBSERVE", "ports": ["trigger", "complete"]})
    routed["edges"].append(trig("s.error", "caught.trigger"))
    runtime = GraphLangRuntime(routed, verbose=False)
    runtime.execute({})
    assert "caught" in runtime.fired and "end" not in runtime.fired
    assert "ZeroDivisionError" in runtime.values[("s", "out_error")]


@needs_kernel
def test_a_timeout_fails_within_the_configured_time():
    started = time.monotonic()
    with pytest.raises(SolveError, match="timed out"):
        run([("s", {"backend": "kernel", "code": "while True: pass", "result": "1", "timeout": 2}, [])])
    assert time.monotonic() - started < 30


@needs_kernel
def test_scope_run_keeps_a_variable_across_nodes_and_scope_node_does_not():
    first = {"backend": "kernel", "code": "counter = 41", "result": "counter"}
    second = {"backend": "kernel", "code": "counter += 1", "result": "counter"}
    assert run([("a", first, []), ("b", second, [])])[1] == {"result": 42}
    with pytest.raises(SolveError, match="NameError"):
        run([("a", {**first, "scope": "node"}, []), ("b", {**second, "scope": "node"}, [])])


@needs_kernel
def test_two_runs_do_not_share_variables():
    run([("a", {"backend": "kernel", "code": "leak = 1", "result": "leak"}, [])])
    _, out = run([("b", {"backend": "kernel", "code": "", "result": "'leak' in globals()"}, [])])
    assert out == {"result": False}


def test_a_failing_subprocess_fails_the_node_or_routes():
    bad = {"backend": "subprocess", "command": PY + ["import sys; sys.exit(3)"]}
    with pytest.raises(SolveError, match="exited 3"):
        run([("s", bad, [])])
    routed = build([("s", {**bad, "on_error": "route"}, ["error", "out_error"])])
    routed["nodes"].append({"id": "caught", "type": "OBSERVE", "ports": ["trigger", "complete"]})
    routed["edges"].append(trig("s.error", "caught.trigger"))
    runtime = GraphLangRuntime(routed, verbose=False)
    runtime.execute({})
    assert "caught" in runtime.fired and "exited 3" in runtime.values[("s", "out_error")]


def test_the_solver_sees_only_path_and_the_variables_the_graph_names(monkeypatch):
    monkeypatch.setenv("GRAFLANG_TEST_SECRET", "s3cret")
    monkeypatch.setenv("GRAFLANG_TEST_SHARED", "visible")
    show = PY + ["import json,os,sys; sys.stdin.read(); print(json.dumps({k: v for k, v in os.environ.items() if k.startswith('GRAFLANG_TEST')}))"]
    _, none = run([("s", {"backend": "subprocess", "command": show}, [])])
    assert none == {"result": {}}                                                    # the host's variables do not leak
    _, some = run([("s", {"backend": "subprocess", "command": show, "env_passthrough": ["GRAFLANG_TEST_SHARED"]}, [])])
    assert some == {"result": {"GRAFLANG_TEST_SHARED": "visible"}}                    # only the one that was named


def test_a_variable_that_is_not_set_fails_the_node_or_routes(monkeypatch):
    monkeypatch.delenv("GRAFLANG_TEST_MISSING", raising=False)
    config = {"backend": "subprocess", "command": PY + ["print(1)"], "env_passthrough": ["GRAFLANG_TEST_MISSING"]}
    with pytest.raises(SolveError, match="GRAFLANG_TEST_MISSING"):
        run([("s", config, [])])
    routed = build([("s", {**config, "on_error": "route"}, ["error", "out_error"])])
    routed["nodes"].append({"id": "caught", "type": "OBSERVE", "ports": ["trigger", "complete"]})
    routed["edges"].append(trig("s.error", "caught.trigger"))
    runtime = GraphLangRuntime(routed, verbose=False)
    runtime.execute({})
    assert "caught" in runtime.fired and "GRAFLANG_TEST_MISSING" in runtime.values[("s", "out_error")]


def test_the_run_log_names_the_variables_but_never_their_values(monkeypatch, caplog):
    monkeypatch.setenv("GRAFLANG_TEST_SHARED", "do-not-log-me")
    with caplog.at_level("INFO"):
        run([("s", {"backend": "subprocess", "command": PY + ["print('{}')"], "env_passthrough": ["GRAFLANG_TEST_SHARED"]}, [])])
    text = "\n".join(r.getMessage() for r in caplog.records) + str([getattr(r, "__dict__", {}) for r in caplog.records])
    assert "GRAFLANG_TEST_SHARED" in text and "do-not-log-me" not in text


def test_a_subprocess_result_of_the_wrong_type_fails_the_node():
    wrong = {"backend": "subprocess", "command": PY + ["print('{\"a\": 1}')"], "out_type": "BOOL"}
    with pytest.raises(SolveError, match="expected BOOL"):
        run([("s", wrong, [])])


def test_a_solve_with_no_computation_is_an_error_at_run_time_too():
    with pytest.raises(ValueError, match="computes nothing"):
        run([("s", {}, [])])


# ---- graf validate ------------------------------------------------------------------------------------------------

def solve(config, ports=("trigger", "complete", "out_result")):
    return {"id": "s", "type": "SOLVE", "config": config, "ports": list(ports)}


def problems(config, ports=("trigger", "complete", "out_result"), base_dir=ROOT):
    return check_solve(solve(config, ports), base_dir)


def test_a_solve_with_nothing_to_compute_is_a_validation_error():
    errors, _ = problems({"label": "x"})
    assert errors and "computes nothing" in errors[0]


def test_graf_validate_reports_backend_errors_through_the_topology_check():
    g = build([("s", {"backend": "kernel", "code": "x = (", "result": "1"}, [])])
    errors, _ = check(g)
    assert any("SOLVE 's'" in e and "syntax error" in e for e in errors)


@pytest.mark.parametrize("config, ports, text", [
    ({"backend": "kernel", "code": "x = (", "result": "1"}, ("trigger", "out_r"), "syntax error"),
    ({"backend": "kernel", "code": "x = 1", "result": "x +"}, ("trigger", "out_r"), "syntax error"),
    ({"backend": "kernel", "code": "x = 1"}, ("trigger", "out_r"), "needs `code` and `result`"),
    ({"backend": "kernel", "code": "x = 1", "result": "x", "scope": "forever"}, ("trigger", "out_r"), "scope must be"),
    ({"backend": "kernel", "code": "x = 1", "result": "x"}, ("trigger",), "exactly one result port"),
    ({"backend": "kernel", "code": "x = 1", "result": "x"}, ("trigger", "out_a", "out_b"), "exactly one result port"),
    ({"backend": "kernel", "code": "x = 1", "result": "x", "on_error": "route"}, ("trigger", "out_r"), "needs an 'error' port"),
    ({"backend": "kernel", "code": "x = 1", "result": "x", "timeout": 0}, ("trigger", "out_r"), "timeout must be"),
    ({"backend": "kernel", "code": "x = 1", "result": "x", "out_type": "COMPLEX"}, ("trigger", "out_r"), "unknown out_type"),
    ({"backend": "kernel", "code": "x = 1", "result": "x", "expression": "1"}, ("trigger", "out_r"), "cannot also have expression"),
    ({"backend": "teleport"}, ("trigger", "out_r"), "unknown backend"),
    ({"backend": "subprocess"}, ("trigger", "out_r"), "needs `command`"),
    ({"backend": "subprocess", "command": ["x"], "env_passthrough": "HOME"}, ("trigger", "out_r"), "list of environment variable names"),
    ({"backend": "subprocess", "command": ["x"], "env_passthrough": ["NOT A NAME"]}, ("trigger", "out_r"), "list of environment variable names"),
    ({"backend": "kernel", "code": "x = 1", "result": "x", "env_passthrough": ["HOME"]}, ("trigger", "out_r"), "applies to backend: subprocess"),
    ({"backend": "subprocess", "command": "python x.py"}, ("trigger", "out_r"), "needs `command`"),
    ({"backend": "subprocess", "command": ["x"], "parse": "magic"}, ("trigger", "out_r"), "unknown parser"),
    ({"backend": "subprocess", "command": ["x"], "parse": {"regex": "("}}, ("trigger", "out_r"), "does not compile"),
    ({"backend": "subprocess", "command": ["x"], "parse": {"tool": "nocolon"}}, ("trigger", "out_r"), "file.py:function"),
])
def test_backend_configuration_errors(config, ports, text):
    errors, _ = problems(config, ports)
    assert any(text in e for e in errors), errors


def test_an_input_the_code_never_uses_is_a_warning():
    _, warnings = problems({"backend": "kernel", "code": "x = a", "result": "x"},
                           ("trigger", "in_a", "in_b", "out_r"))
    assert any("in_b" in w and "never used" in w for w in warnings)
    assert not any("in_a" in w for w in warnings)


def test_things_the_user_supplies_are_warnings_not_errors(tmp_path):
    (tmp_path / "parsers.py").write_text("def other(s):\n    return s\n", encoding="utf-8")
    config = {"backend": "subprocess", "command": ["no-such-solver-xyz"], "parse": {"tool": "parsers.py:z3_result"},
              "requirements": ["no_such_requirement_xyz"]}
    errors, warnings = problems(config, base_dir=tmp_path)
    assert errors == []
    text = " | ".join(warnings)
    assert "no-such-solver-xyz" in text and "does not define a function 'z3_result'" in text and "no_such_requirement_xyz" in text
    errors, warnings = problems({**config, "parse": {"tool": "missing.py:f"}}, base_dir=tmp_path)
    assert errors == [] and any("was not found next to the graph" in w for w in warnings)


def test_a_passthrough_variable_that_is_not_set_here_is_a_warning(monkeypatch):
    monkeypatch.delenv("GRAFLANG_TEST_MISSING", raising=False)
    errors, warnings = problems({"backend": "subprocess", "command": ["python3"], "env_passthrough": ["GRAFLANG_TEST_MISSING"]},
                                ("trigger", "out_r"))
    assert errors == [] and any("GRAFLANG_TEST_MISSING is not set here" in w for w in warnings)


def test_validation_never_runs_a_custom_parser(tmp_path):
    marker = tmp_path / "ran"
    (tmp_path / "parsers.py").write_text(f"open({str(marker)!r}, 'w').write('x')\ndef f(s):\n    return s\n", encoding="utf-8")
    problems({"backend": "subprocess", "command": ["x"], "parse": {"tool": "parsers.py:f"}}, base_dir=tmp_path)
    assert not marker.exists()


# ---- MUTATE may not add code --------------------------------------------------------------------------------------

POLICY = {"policies": {"m": "graphlang/policies/mutation_safety.cedar"}}


def mutate_run(delta):
    g = {"version": "1.0-graph", "workflow": {"name": "t", "inputs": [{"name": "d", "type": "JSON"}], "outputs": []},
         "nodes": [{"id": "start", "type": "INPUT", "ports": ["entry", "out_d"]},
                   {"id": "mut", "type": "MUTATE", "ports": ["trigger", "applied", "rejected", "in_delta", "out_reason"],
                    "config": {"policy_ref": "policies.m"}},
                   {"id": "after", "type": "OBSERVE", "ports": ["trigger", "complete"]},
                   {"id": "refused", "type": "OBSERVE", "ports": ["trigger", "complete"]}],
         "edges": [trig("start.entry", "mut.trigger"), trig("mut.applied", "after.trigger"),
                   trig("mut.rejected", "refused.trigger"), bind("start.out_d", "mut.in_delta")],
         "resources": POLICY, "_source_dir": str(ROOT)}
    runtime = GraphLangRuntime(g, verbose=False)
    runtime.execute({"d": delta})
    return runtime, ("applied" if "after" in runtime.fired else "rejected"), runtime.values.get(("mut", "out_reason"))


def add_node(config):
    return {"action": "add_node", "payload": {"id": "extra", "type": "SOLVE", "ports": ["trigger", "complete", "out_r"],
                                              "config": config}}


def test_a_delta_without_code_keys_is_unaffected():
    delta = {"action": "add_node", "payload": {"id": "extra", "type": "RECOVER", "ports": ["trigger", "halt"],
                                               "config": {"label": "x"}}}
    runtime, verdict, _ = mutate_run(delta)
    assert verdict == "applied" and "extra" in runtime.G


@pytest.mark.parametrize("config", [
    {"backend": "subprocess", "command": ["rm", "-rf", "/tmp/x"]},
    {"backend": "kernel", "code": "import os", "result": "1"},
    {"expression": "1", "parse": {"tool": "evil.py:f"}},
])
def test_a_delta_cannot_add_a_node_that_runs_code(config):
    runtime, verdict, reason = mutate_run(add_node(config))
    assert verdict == "rejected" and "extra" not in runtime.G and "graph file" in reason


def test_a_delta_cannot_change_what_a_node_runs():
    for key in sorted(CODE_KEYS):
        runtime, verdict, reason = mutate_run({"action": "update_config",
                                               "payload": {"node_id": "after", "key": key, "value": "x"}})
        assert verdict == "rejected" and key in reason
        assert key not in runtime.G.nodes["after"].get("config", {})


def test_code_cannot_be_smuggled_in_a_nested_value():
    nested = {"nodes": [{"id": "w", "type": "SOLVE", "config": {"backend": "subprocess", "command": ["x"]}, "ports": ["trigger"]}]}
    runtime, verdict, _ = mutate_run({"action": "update_config",
                                      "payload": {"node_id": "after", "key": "subgraph", "value": nested}})
    assert verdict == "rejected" and "subgraph" not in runtime.G.nodes["after"].get("config", {})
    assert code_keys_in({"a": [{"b": {"command": 1}}], "code": 2}) == ["code", "command"]
    assert code_keys_in({"expression": "1", "label": "x"}) == []


# ---- what the executors confine, and what they do not (design E8; see "What the executors do not confine" in the user guide) ----

def test_a_subprocess_cannot_use_more_memory_than_memory_mb():
    hog = PY + ["import sys; sys.stdin.read(); x = bytearray(600 * 1024 * 1024); print(1)"]
    with pytest.raises(SolveError):
        run([("s", {"backend": "subprocess", "command": hog, "memory_mb": 256, "timeout": 30, "parse": "first_line", "out_type": "TEXT"}, [])])
    _, ok = run([("s", {"backend": "subprocess", "command": PY + ["import sys; sys.stdin.read(); print(1)"], "memory_mb": 256,
                                          "parse": "first_line", "out_type": "TEXT"}, [])])
    assert ok == {"result": "1"}


def test_KNOWN_a_subprocess_can_read_files_outside_the_graph_folder(tmp_path):
    """Pinned so a change is deliberate: there is no filesystem or network confinement, only memory, time and environment limits."""
    secret = tmp_path / "outside.txt"
    secret.write_text("42")
    read = PY + [f"import sys; sys.stdin.read(); print(open({str(secret)!r}).read())"]
    _, out = run([("s", {"backend": "subprocess", "command": read, "out_type": "TEXT", "parse": "first_line"}, [])])
    assert out == {"result": "42"}


@needs_kernel
def test_KNOWN_a_kernel_runs_with_the_runtime_environment(monkeypatch):
    monkeypatch.setenv("GRAFLANG_TEST_SECRET", "s3cret")
    _, out = run([("k", {"backend": "kernel", "code": "import os", "result": "os.environ.get('GRAFLANG_TEST_SECRET')", "out_type": "TEXT"}, [])])
    assert out == {"result": "s3cret"}


def test_a_kernel_name_picks_the_kernel_and_one_kernel_is_kept_per_name(monkeypatch):
    from graphlang.grafr import kernel as k

    started = []

    class Fake:
        def __init__(self, seed=None, kernel_name="python3", cwd=None):
            started.append(kernel_name)

        def close(self):
            pass

    monkeypatch.setattr(k, "KernelSession", Fake)
    pool = k.KernelPool("sagemath")
    for name in (None, None, "python3", "python3"):
        with pool.session("run", None, name):
            pass
    assert started == ["sagemath", "python3"]
    with pool.session("node", None, None):              # a fresh kernel for the node, of the default name
        pass
    assert started[-1] == "sagemath"
    pool.close()


def test_a_kernel_name_must_be_text():
    errors, _ = check_solve({"id": "s", "type": "SOLVE", "ports": ["trigger", "complete", "out_x"],
                                "config": {"backend": "kernel", "code": "x = 1", "result": "x", "kernel_name": 3}}, Path("."))
    assert any("kernel_name" in e for e in errors)


# ---- the backend spelling: subprocess runs a program; jupyter:<kernel> runs Python in that kernel -------------------
from graphlang.grafr import kernel as kernel_module  # noqa: E402
from graphlang.grafr.solve_backend import is_code_backend, kernel_for, parse_backend  # noqa: E402


@pytest.mark.parametrize("value, expected", [
    ("subprocess", ("subprocess", None)),
    ("jupyter", ("jupyter", None)),                        # the run's own kernel
    ("kernel", ("jupyter", None)),                         # the older spelling, still valid
    ("jupyter:ipython", ("jupyter", "python3")),           # the standard Python kernel is called python3 in Jupyter
    ("jupyter:python", ("jupyter", "python3")),
    ("jupyter:sagemath", ("jupyter", "sagemath")),
    (" jupyter : zinets2 ", ("jupyter", "zinets2")),
])
def test_parse_backend_reads_the_family_and_the_kernel(value, expected):
    assert parse_backend(value) == expected and is_code_backend(value)


@pytest.mark.parametrize("value", ["jupyter:", "subprocess:python3", "kernel:python3", "docker", "", 3, None, ["jupyter"]])
def test_parse_backend_refuses_the_rest(value):
    with pytest.raises(ValueError):
        parse_backend(value)
    assert not is_code_backend(value)


def test_the_kernel_of_a_node_comes_from_its_backend_then_kernel_name():
    assert kernel_for({"backend": "jupyter:ipython"}) == "python3"
    assert kernel_for({"backend": "jupyter:sagemath", "kernel_name": "sagemath"}) == "sagemath"
    assert kernel_for({"backend": "kernel", "kernel_name": "sagemath"}) == "sagemath"          # an existing graph
    assert kernel_for({"backend": "jupyter"}) is None and kernel_for({"backend": "kernel"}) is None


@needs_kernel
def test_a_jupyter_ipython_node_runs_its_python_in_the_standard_kernel():
    _, out = run([("k", {"backend": "jupyter:ipython", "code": "total = sum(values)", "result": "total"}, ["in_values"])], {"values": [1, 2, 3]})
    assert out == {"result": 6}


def test_a_node_starts_the_kernel_its_backend_names(monkeypatch):
    started = []

    class Fake:
        def __init__(self, seed=None, kernel_name="python3", cwd=None):
            started.append(kernel_name)

        def execute(self, inputs, code, result, timeout):
            return 1

        def close(self):
            pass

    monkeypatch.setattr(kernel_module, "KernelSession", Fake)
    run([("a", {"backend": "jupyter:sagemath", "code": "x = 1", "result": "x"}, [])])
    run([("b", {"backend": "kernel", "kernel_name": "zinets2", "code": "x = 1", "result": "x"}, [])])
    assert started == ["sagemath", "zinets2"]


@pytest.mark.parametrize("backend", ["jupyter:ipython", "jupyter", "kernel", "subprocess"])
def test_every_code_backend_counts_as_a_program_for_the_safety_checks(backend):
    from graphlang import workspace as ws
    from graphlang.grafr.capabilities import node_context
    node = {"id": "s", "type": "SOLVE", "config": {"backend": backend}, "ports": []}
    assert ws.runs_program(node)
    assert node_context(node)["executor"] == ("subprocess" if backend == "subprocess" else "kernel")     # policies keep seeing "kernel"


@pytest.mark.parametrize("config, text", [
    ({"backend": "jupyter:", "code": "x = 1", "result": "x"}, "names no kernel"),
    ({"backend": "subprocess:python3", "command": ["echo"]}, "takes no kernel"),
    ({"backend": "docker", "code": "x = 1", "result": "x"}, "unknown backend"),
    ({"backend": "jupyter:sagemath", "kernel_name": "zinets2", "code": "x = 1", "result": "x"}, "name it once"),
])
def test_validate_explains_a_bad_backend(config, text):
    errors, _ = problems(config)
    assert any(text in e for e in errors), errors


def test_the_code_of_a_jupyter_node_is_python_and_a_kernel_for_another_language_is_refused(monkeypatch):
    languages = {"deno": "typescript", "julia-1.10": "julia", "sagemath": "sage", "python3": "python", "mine": "python3"}
    monkeypatch.setattr(kernel_module, "kernel_language", lambda name: languages.get(name))
    config = {"code": "x = 1", "result": "x"}
    for name in ("python3", "sagemath", "mine"):                                 # Python, Sage (a Python superset), a kernel saying python3
        assert problems({"backend": f"jupyter:{name}", **config})[0] == []
    assert problems({"backend": "jupyter:notinstalled", **config})[0] == []     # not known here: the run reports it
    for name, language in (("deno", "typescript"), ("julia-1.10", "julia")):
        errors, _ = problems({"backend": f"jupyter:{name}", **config})
        assert errors and language in errors[0] and "Python" in errors[0], errors
    errors, _ = problems({"backend": "kernel", "kernel_name": "deno", **config})      # the same rule for the older spelling
    assert errors and "typescript" in errors[0]


def test_a_kernel_for_another_language_is_refused_when_it_starts_too(monkeypatch):
    monkeypatch.setattr(kernel_module, "kernel_language", lambda name: "javascript")
    with pytest.raises(kernel_module.KernelError, match="javascript.*Python"):
        kernel_module.KernelSession(kernel_name="javascript")
