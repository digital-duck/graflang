"""Persistent Jupyter kernel backend for SOLVE (`config.backend: jupyter:<kernel>`), over jupyter_client.

The `code` and `result` of such a node are PYTHON, always: the cell this module sends (`build_cell`) is Python source, so the
kernel must run Python. That is the standard IPython kernel (`jupyter:ipython`, the kernelspec `python3`), a virtualenv's own
kernel, or a Python-based one such as `sagemath`. A kernel for another language (deno, julia, ...) is refused with a clear
message, by `graf validate` and again when the kernel starts. Supporting one means a cell writer for that language (the
inputs bound as variables, `code` run, `result` printed after the marker) beside `build_cell`; none exists yet.

A kernel runs the node's `code` (trusted: it is written in the graph file, never taken from a model). Inputs reach the code
as data: they travel as one JSON string literal and are bound to variables, so a bound value that looks like Python is
still only a string. The node's `result` expression is evaluated after the code and its JSON value is read back from a
marker line on stdout; anything else the code prints is ignored.

Scope: `run` shares one kernel across all kernel nodes of a run (started on the first firing, shut down when the run ends,
including on Ctrl-C); `node` starts a fresh kernel for each firing. A timeout restarts the kernel, so its variables are gone.

Sockets: on POSIX a kernel talks over Unix sockets (files named `kernel-ipc-<n>`). They go in $GRAFLANG_KERNEL_DIR when it is set,
else in a private temporary folder of this process (removed at exit); never in the current folder.

Needs `pip install graflang[kernel]` (jupyter_client and ipykernel). Nothing here is imported until a kernel node fires.
"""
from __future__ import annotations

import atexit
import json
import keyword
import os
import queue
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

CELL_LANGUAGE = "python"                  # the language of a kernel node's `code` and `result`: build_cell writes Python
PYTHON_LANGUAGES = frozenset({"python", "ipython", "sage"})       # kernelspec `language` values that run Python source (Sage's is a superset)
STARTUP_TIMEOUT = 60
# Nobody can type into a kernel node: `input()` would wait for a reply that never comes, until the node's timeout. A closed stdin is what a
# `subprocess` node sees, so `input()` raises EOFError at once (the recipes catch it and take their "no input" branch).
NO_STDIN_CELL = (                                   # in the user namespace: ipykernel puts its own `input` into the builtins for every cell, so a builtins patch would not last
    "def input(prompt=''):\n"
    "    raise EOFError('a kernel node has no terminal to read from')\n"
)
# Kernels start one at a time in a process: jupyter_client names a kernel's sockets by checking which names are free, so two
# kernels starting at once (threads running graphs side by side) can take the same ones and read each other's messages
# ("Invalid Signature", "Kernel died"). Once started they run independently.
_START_LOCK = threading.Lock()
MARKER = "__GRAFLANG_RESULT__"
_private_dir: Optional[str] = None


def ipc_prefix() -> str:
    """The absolute name the kernels' Unix sockets start with (jupyter_client adds `-<n>`). Without it jupyter_client uses
    `kernel-ipc` relative to the current folder, which litters wherever the program was started. The folder is made 0700:
    the sockets accept code, so only this user may reach them. Keep it short: a socket path is limited to about 100 bytes."""
    global _private_dir
    folder = os.environ.get("GRAFLANG_KERNEL_DIR")
    if not folder:
        if _private_dir is None:
            _private_dir = tempfile.mkdtemp(prefix="graflang-kernels-")
            atexit.register(shutil.rmtree, _private_dir, True)
        folder = _private_dir
    folder = os.path.abspath(folder)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    return os.path.join(folder, "kernel-ipc")


class KernelError(RuntimeError):
    """The code raised, timed out, or did not produce a JSON result."""


def build_cell(inputs: Dict[str, Any], code: str, result: str) -> str:
    """The text one firing executes: bind the inputs, run `code`, print `result` as JSON after the marker.

    The inputs are serialised to JSON and embedded with `repr`, which yields a string literal that cannot end early, so no
    input value can change the code that runs."""
    for name in inputs:
        if not name.isidentifier() or keyword.iskeyword(name):
            raise KernelError(f"input {name!r} is not a usable Python variable name")
    payload = json.dumps(inputs, default=str)
    return (f"import json as __json\nglobals().update(__json.loads({payload!r}))\n"
            f"{code.rstrip()}\n"
            f"print({MARKER!r} + __json.dumps({result}))\n")


def kernel_language(kernel_name: str) -> Optional[str]:
    """The `language` an installed kernel declares in its kernelspec (`python`, `javascript`, ...), lower case; None when the kernel
    is not installed here or jupyter_client is missing (then nothing is known, and starting it reports the problem)."""
    try:
        from jupyter_client.kernelspec import KernelSpecManager
        return (KernelSpecManager().get_kernel_spec(kernel_name).language or "").strip().lower() or None
    except Exception:
        return None


def runs_python(language: Optional[str]) -> bool:
    """Does a kernel declaring `language` run Python source? Unknown (None) counts as yes: it is only refused on evidence."""
    if language is None:
        return True
    return language.rstrip("0123456789") in PYTHON_LANGUAGES


def python_kernel_problem(kernel_name: str) -> Optional[str]:
    """Why `kernel_name` cannot run a node's Python cell, or None (it can, or it is not known here)."""
    language = kernel_language(kernel_name)
    if runs_python(language):
        return None
    return (f"kernel {kernel_name!r} runs {language}, but the code and result of a jupyter backend are written in {CELL_LANGUAGE.capitalize()}; "
            f"use a Python kernel such as jupyter:ipython ({CELL_LANGUAGE} is the only language supported so far)")


def read_result(stdout: str) -> Any:
    """The JSON value on the last marker line. Raises KernelError if there is none."""
    for line in reversed(stdout.splitlines()):
        if line.startswith(MARKER):
            try:
                return json.loads(line[len(MARKER):])
            except ValueError as e:
                raise KernelError(f"the result is not valid JSON: {e}") from None
    raise KernelError("the code produced no result")


class KernelSession:
    """One running kernel."""

    def __init__(self, seed: Optional[int] = None, kernel_name: str = "python3", cwd: Optional[str] = None):
        try:
            from jupyter_client.manager import KernelManager
        except ImportError:
            raise KernelError("the jupyter backend needs jupyter_client and ipykernel: pip install 'graflang[kernel]'") from None
        problem = python_kernel_problem(kernel_name)
        if problem:
            raise KernelError(problem)
        try:
            # Unix sockets are protected by file permissions; the default TCP ports on localhost would let any local user
            # connect and run code as this user.
            with _START_LOCK:
                ipc = os.name == "posix"
                self.km = KernelManager(kernel_name=kernel_name, transport="ipc" if ipc else "tcp", **({"ip": ipc_prefix()} if ipc else {}))
                self.km.start_kernel()
                self.kc = self.km.client()
                self.kc.start_channels()
                self.kc.wait_for_ready(timeout=STARTUP_TIMEOUT)
        except Exception as e:
            self.close()
            raise KernelError(f"could not start the {kernel_name!r} kernel: {e}") from None
        self._run(NO_STDIN_CELL, STARTUP_TIMEOUT)
        if cwd:                                         # relative paths in a SOLVE's code are the graph's folder, as for `backend: subprocess`
            self._run(f"import os as __os; __os.chdir({str(cwd)!r})\n", STARTUP_TIMEOUT)
        if seed is not None:
            self._run(f"import random as __random; __random.seed({int(seed)})\n"
                      f"try:\n    import numpy as __numpy; __numpy.random.seed({int(seed)})\nexcept ImportError:\n    pass\n",
                      STARTUP_TIMEOUT)

    def execute(self, inputs: Dict[str, Any], code: str, result: str, timeout: float) -> Any:
        return read_result(self._run(build_cell(inputs, code, result), timeout))

    def _run(self, cell: str, timeout: float) -> str:
        """Execute `cell` and return its stdout. Raises KernelError on an exception or after `timeout` seconds."""
        msg_id = self.kc.execute(cell, store_history=False, allow_stdin=False)
        deadline = time.monotonic() + timeout
        stdout, failure = [], None
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._restart()
                raise KernelError(f"timed out after {timeout}s (the kernel was restarted)")
            try:
                msg = self.kc.get_iopub_msg(timeout=min(remaining, 1.0))
            except queue.Empty:
                continue
            if msg["parent_header"].get("msg_id") != msg_id:
                continue
            kind, content = msg["msg_type"], msg["content"]
            if kind == "stream" and content.get("name") == "stdout":
                stdout.append(content["text"])
            elif kind == "error":
                failure = f"{content['ename']}: {content['evalue']}"
            elif kind == "status" and content.get("execution_state") == "idle":
                break
        if failure:
            raise KernelError(failure)
        return "".join(stdout)

    def _restart(self) -> None:
        try:
            with _START_LOCK:
                self.km.restart_kernel(now=True)
                self.kc.wait_for_ready(timeout=STARTUP_TIMEOUT)
        except Exception:
            pass

    def close(self) -> None:
        for stop in (lambda: self.kc.stop_channels(), lambda: self.km.shutdown_kernel(now=True)):
            try:
                stop()
            except Exception:                       # a half-started session has no client yet; nothing to stop
                pass


class KernelPool:
    """The kernels of one run (one per kernel name, started when first needed). The root runtime owns it and closes it when the run ends."""

    def __init__(self, default_kernel: str = "python3", cwd: Optional[str] = None):
        self.default_kernel = default_kernel            # `graf run --kernel-name`: the kernel of a SOLVE that names none
        self.cwd = cwd                                  # the graph's folder: where the kernels run
        self._shared: Dict[str, KernelSession] = {}
        self._registered = False

    @contextmanager
    def session(self, scope: str = "run", seed: Optional[int] = None, kernel_name: Optional[str] = None) -> Iterator[KernelSession]:
        kernel_name = kernel_name or self.default_kernel
        if scope == "node":
            fresh = KernelSession(seed, kernel_name, self.cwd)
            try:
                yield fresh
            finally:
                fresh.close()
            return
        if kernel_name not in self._shared:
            self._shared[kernel_name] = KernelSession(seed, kernel_name, self.cwd)      # the seed applies when the run's kernel starts
            if not self._registered:
                atexit.register(self.close)         # a safety net if the runtime never reaches its `finally`
                self._registered = True
        yield self._shared[kernel_name]

    def close(self) -> None:
        sessions, self._shared = list(self._shared.values()), {}
        for s in sessions:
            s.close()
