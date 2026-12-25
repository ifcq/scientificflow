"""Single-use interpreter for explicitly trusted desktop Python scripts.

Only standard ScientificFlow data packages cross the process boundary. This is
crash containment, not a sandbox. Never launched by a project or object reader.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, replace
from hashlib import sha256
from importlib import metadata
import json
from pathlib import Path
import platform
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from scientificflow.function_library import FunctionDefinition, FunctionLibrary, library
from scientificflow.graph_runtime import _invoke_bound
from scientificflow.project_manager import ProjectManager, loads_project
from scientificflow.result_objects import write_object, read_object, type_descriptor

MAX_SCRIPT = 2 * 1024 * 1024
LOG_LIMIT = 4096


def environment_key():
    packages = sorted((d.name.lower(), d.version) for d in metadata.distributions())
    fields = [sys.implementation.name, sys.version, sys.platform, platform.machine(), packages]
    return sha256(json.dumps(fields, ensure_ascii=True).encode("ascii")).hexdigest()


def read_bounded(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name} exceeds {limit} bytes")
    return data


def _run_child(folder, source, request):
    (folder / "nodes.py").write_bytes(source)
    (folder / "request.json").write_text(json.dumps(request), encoding="ascii")
    tail = bytearray()

    def drain(stream):
        while chunk := stream.read(8192):
            tail.extend(chunk)
            del tail[:-LOG_LIMIT]

    with subprocess.Popen(
        [sys.executable, "-E", "-s", "-B", "-u", "-X", "utf8", "-m",
         "scientificflow.python_worker", str(folder)],
        cwd=Path(__file__).resolve().parents[1], stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as child:
        reader = Thread(target=drain, args=(child.stdout,), daemon=True)
        reader.start()
        try:
            code = child.wait(timeout=30 if request["mode"] == "discover" else None)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise ValueError("Python registration exceeded 30 seconds. Check module-level code.") from None
        finally:
            reader.join()
        log = tail.decode("utf-8", "replace").strip()
        if code or not (folder / "complete").is_file():
            raise RuntimeError(f"Python worker exited ({code}). {log or 'No result was committed.'}")
        return log


def _read_value(path, spec, *, stored=False):
    with path.open("rb") as stream:
        actual, value = read_object(stream, stored=stored)
    if actual != spec:
        raise ValueError(f"Expected {spec.id}, received {actual.id}")
    return value


@dataclass(frozen=True, eq=False)
class PythonCall:
    definition: FunctionDefinition
    source: bytes
    module: str
    environment: str
    contract: str

    def __call__(self, **kwargs):
        return self.execute(kwargs, lambda _: None)

    def execute(self, kwargs, log):
        with TemporaryDirectory(prefix="sf-call-") as tmp:
            folder = Path(tmp)
            for i, p in enumerate(self.definition.parameters):
                with (folder / f"in{i}").open("wb") as stream:
                    write_object(stream, p.type, kwargs[p.name])
            output = _run_child(folder, self.source, dict(
                mode="call", module=self.module, identifier=self.definition.id,
                environment=self.environment, contract=self.contract))
            if output:
                log(output)
            values = tuple(_read_value(folder / f"out{i}", p.type, stored=True)
                           for i, p in enumerate(self.definition.outputs))
            return values if self.definition.split_output else values[0]


def package_digest(stream):
    start = stream.tell()
    digest = sha256()
    while block := stream.read(1024*1024):
        digest.update(block)
    stream.seek(start)
    return digest.hexdigest()


@contextmanager
def register_script(path: Path, reviewed: bytes | None = None):
    source = read_bounded(path, MAX_SCRIPT) if reviewed is None else reviewed
    module = "local." + path.stem
    with TemporaryDirectory(prefix="sf-register-") as tmp:
        folder = Path(tmp)
        log = _run_child(folder, source, dict(mode="discover", module=module))
        env = (folder / "environment").read_text(encoding="ascii")
        with (folder / "definitions").open("rb") as package:
            yield source, module, package, env, log


def discover(path: Path, *, reviewed: bytes | None = None):
    with register_script(path, reviewed) as (source, module, package, env, log):
        return restore_definitions(source, module, package, env), log, env


def restore_definitions(source, module, package, env):
    """Rebuild approved calls from data-only registration metadata. No import."""
    start = package.tell()
    contract = package_digest(package)
    _, boards = loads_project(package, FunctionLibrary())
    package.seek(start)
    key = sha256(source + bytes.fromhex(env)).digest()
    definitions = []
    for n in boards[0].capture().nodes:
        d = n.definition
        if not n.unavailable or n.source or d.id.startswith("scientificflow."):
            raise ValueError(f"Reserved node ID: {d.id}")
        call = PythonCall(d, source, module, env, contract)
        definitions.append(replace(d, function=call, runtime_key=key))
    if not definitions:
        raise ValueError("No registered @node functions found.")
    return definitions


def worker(folder):
    request = json.loads((folder / "request.json").read_text(encoding="ascii"))
    env = environment_key()
    if request["mode"] == "call" and env != request["environment"]:
        raise RuntimeError("Python environment changed. Restart and load the script again.")
    before = {d.id for d in library.definitions}
    runpy.run_path(str(folder / "nodes.py"), run_name=request["module"])
    added = [d for d in library.definitions if d.id not in before]
    if not added:
        raise ValueError("No @node functions found. Import node from scientificflow.function_library.")
    # Reuse the strict project codec for types, defaults and the entire effect
    # declaration. Reject dynamic changes before executing any function.
    manager = ProjectManager()
    for d in added:
        if d.id.startswith("scientificflow."):
            raise ValueError(f"Reserved node ID: {d.id}")
        for field in (*d.parameters, *d.outputs):
            type_descriptor(field.type)
        manager._board().place(d.id, 0, 0)
    path = folder / "definitions"
    with path.open("w+b") as package:
        manager.write_project(package)
        package.seek(0)
        contract = package_digest(package)
    if request["mode"] == "discover":
        (folder / "environment").write_text(env, encoding="ascii")
    else:
        if contract != request["contract"]:
            raise ValueError("Node interface changed after registration. Restart and load again.")
        definition = next(d for d in added if d.id == request["identifier"])
        kwargs = {p.name: _read_value(folder / f"in{i}", p.type)
                  for i, p in enumerate(definition.parameters)}
        outputs = _invoke_bound(definition, kwargs)
        for i, port in enumerate(definition.outputs):
            with (folder / f"out{i}").open("wb") as stream:
                write_object(stream, port.type, outputs[port.id])
    (folder / "complete").touch()


if __name__ == "__main__":
    worker(Path(sys.argv[1]))
