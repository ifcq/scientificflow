"""Local same-origin FastAPI transport for the Graph Editor.

Only the explicitly whitelisted editor commands and built frontend assets
are served. Project files pass through safe data-only upload/download.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import re
import secrets
import tempfile
from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.background import BackgroundTask

from scientificflow.graph_editor import BoardEditor
from scientificflow.graph_runtime import GraphBusyError, GraphValidationError
from scientificflow.object_system import ValueTypeError
from scientificflow.result_objects import MAX_DEPTH, ObjectFormatError
from scientificflow.project_manager import ProjectFormatError, ProjectManager

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_COMMAND_BYTES = 32_768
DIST = Path(__file__).resolve().parent / "web_dist"
TOKEN_MARKER = "__SF_TOKEN__"


def _reject_nonfinite(value: str):
    raise ValueError(f"invalid JSON constant: {value}")


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


async def _command_body(request: Request) -> dict:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "expected application/json")
    length = request.headers.get("content-length")
    if length is not None:
        try:
            size = int(length)
        except ValueError as exc:
            raise HTTPException(400, "invalid Content-Length") from exc
        if size < 0 or size > MAX_COMMAND_BYTES:
            raise HTTPException(413, "command body is too large")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_COMMAND_BYTES:
            raise HTTPException(413, "command body is too large")
        raw.extend(chunk)
    try:
        payload = json.loads(raw.decode("utf-8"), parse_constant=_reject_nonfinite,
                             object_pairs_hook=_unique_json_object)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(400, "invalid JSON body") from exc
    if not isinstance(payload, dict):
        raise HTTPException(400, "command body must be a JSON object")
    return payload


async def _object_body(request: Request, output):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "expected application/octet-stream")
    length = request.headers.get("content-length")
    try:
        size = int(length) if length is not None else None
    except ValueError as exc:
        raise HTTPException(400, "invalid Content-Length") from exc
    if size is not None and size < 0:
        raise HTTPException(400, "invalid Content-Length")
    async for chunk in request.stream():
        await run_in_threadpool(output.write, chunk)
    if size is not None and output.tell() != size:
        raise HTTPException(400, "Content-Length does not match body")
    output.seek(0)


def _download(writer, filename):
    output = tempfile.TemporaryFile()
    try:
        writer(output)
        size = output.tell()
        output.seek(0)
    except BaseException:
        output.close()
        raise
    return StreamingResponse(iter(lambda: output.read(1024*1024), b""),
                             media_type="application/octet-stream",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                      "Content-Length": str(size)},
                             background=BackgroundTask(output.close))


def create_app(editor: BoardEditor | None = None, *, port: int = DEFAULT_PORT,
               dist: Path = DIST, project_manager: ProjectManager | None = None) -> FastAPI:
    if editor is not None and project_manager is not None:
        raise ValueError("provide an editor or project manager, not both")
    manager = project_manager if project_manager is not None else (
        ProjectManager(editor.functions, initial=editor) if editor is not None else ProjectManager())
    expected_host = f"{HOST}:{port}"
    expected_origin = f"http://{expected_host}"
    token = secrets.token_urlsafe(32)
    dist = Path(dist)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        # Stop is cooperative. Wait until any running trusted function returns.
        manager.stop_all()
        await asyncio.to_thread(manager.wait_all)

    app = FastAPI(title="ScientificFlow local editor", docs_url=None, redoc_url=None,
                  openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def local_only(request: Request, call_next: Callable):
        # Refuse DNS rebinding/foreign origins even on the loopback listener.
        if request.headers.get("host") != expected_host:
            return JSONResponse({"detail": "unexpected Host; use the local ScientificFlow URL"}, status_code=403)
        origin = request.headers.get("origin")
        if origin is not None and origin != expected_origin:
            return JSONResponse({"detail": "foreign Origin is not allowed"}, status_code=403)
        if request.url.path.startswith("/api/"):
            provided = request.headers.get("x-scientificflow-token", "")
            if not secrets.compare_digest(provided.encode("utf-8"), token.encode("ascii")):
                return JSONResponse({"detail": "missing or invalid local session token"}, status_code=403)
            if request.method != "GET" and origin != expected_origin:
                return JSONResponse({"detail": "same-origin command required"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
            "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    @app.get("/", response_class=HTMLResponse)
    def index():
        path = dist / "index.html"
        if not path.is_file():
            raise HTTPException(503, "frontend is not built; run npm run build in frontend")
        html = path.read_text(encoding="utf-8")
        if html.count(TOKEN_MARKER) != 1:
            raise HTTPException(503, "frontend build has no valid session token marker")
        return HTMLResponse(html.replace(TOKEN_MARKER, token))

    @app.get("/api/bootstrap")
    def bootstrap():
        return manager.bootstrap()

    @app.get("/api/state")
    def state(board: str | None = None, project: str | None = None, since: str | None = None):
        try:
            view = manager.view(board, project, since=since)
            return Response(status_code=204) if view is None else view
        except GraphValidationError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/command/{action}")
    async def command(action: str, request: Request, board: str | None = None, project: str | None = None):
        payload = await _command_body(request)
        try:
            return await run_in_threadpool(manager.board_command, action, payload, board, project)
        except GraphBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (GraphValidationError, ValueTypeError, ObjectFormatError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/result/{node_id}/{port}/preview")
    def inspect_result(node_id: str, port: str, path: str = "", offset: int = 0,
                       board: str | None = None, project: str | None = None):
        if len(path) > MAX_DEPTH * 12 or (path and not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,10})*", path)):
            raise HTTPException(400, "invalid preview path")
        indices = tuple(int(index) for index in path.split(".")) if path else ()
        try:
            return manager.inspect(board, project, node_id, port, indices, offset)
        except (GraphValidationError, ObjectFormatError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/result/{node_id}/{port}/download")
    def download_result(node_id: str, port: str, board: str | None = None, project: str | None = None,
                        result_key: str | None = None):
        try:
            return _download(lambda output: manager.write_object(output, board, project, node_id, port, result_key),
                             "scientificflow-object.sfobj")
        except GraphBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (GraphValidationError, ObjectFormatError, ValueTypeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/object/import")
    async def import_object(request: Request, x: float, y: float,
                            board: str | None = None, project: str | None = None):
        try:
            with tempfile.TemporaryFile() as data:
                await _object_body(request, data)
                return await run_in_threadpool(manager.import_object, data, x, y, board, project)
        except GraphBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (GraphValidationError, ObjectFormatError, ValueTypeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/project/command/{action}")
    async def project_command(action: str, request: Request,
                              board: str | None = None, project: str | None = None):
        payload = await _command_body(request)
        try:
            return await run_in_threadpool(manager.command, action, payload, board, project)
        except GraphBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (GraphValidationError, ProjectFormatError, ValueTypeError, ObjectFormatError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/project/download")
    def download_project(project: str | None = None):
        try:
            return _download(lambda output: manager.write_project(output, project), "scientificflow-project.sfproject")
        except GraphBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (GraphValidationError, ProjectFormatError, ValueTypeError, ObjectFormatError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/project/open")
    async def open_project(request: Request, project: str | None = None):
        try:
            with tempfile.TemporaryFile() as data:
                await _object_body(request, data)
                return await run_in_threadpool(manager.open_project, data, project)
        except GraphBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (GraphValidationError, ProjectFormatError, ValueTypeError, ObjectFormatError) as exc:
            raise HTTPException(400, str(exc)) from exc

    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="frontend-assets")
    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")
    if not (DIST / "index.html").is_file():
        parser.error("frontend not built; run npm run build in frontend")
    print(f"ScientificFlow local workspace: http://{HOST}:{args.port}/", flush=True)
    uvicorn.run(create_app(port=args.port), host=HOST, port=args.port, proxy_headers=False,
                server_header=False, access_log=False)


if __name__ == "__main__":
    main()
