"""Local stdlib HTTP server serving the bundled bone-snap 3D browser studio."""

from __future__ import annotations

import base64
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import threading
import webbrowser

from .bridge import WorkerBridge

UI_DIST_DIR = Path(__file__).resolve().parent / "ui_dist"

_EXTRA_MIME_TYPES = {
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".glb": "model/gltf-binary",
    ".fbx": "application/octet-stream",
    ".gltf": "model/gltf+json",
    ".whl": "application/zip",
    ".wasm": "application/wasm",
    ".svg": "image/svg+xml",
}


def _read_optional_glb(path: str | Path | None) -> tuple[bytes | None, str]:
    if path is None:
        return None, ""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Initial GLB file not found: {p}")
    return p.read_bytes(), p.name


def parse_multipart_form(content_type: str, body: bytes) -> dict[str, bytes]:
    """Parse multipart/form-data bytes without deprecated stdlib cgi."""
    header_prefix = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n"
    ).encode("latin-1")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_prefix + body)
    if not msg.is_multipart():
        raise ValueError("Expected multipart/form-data request body.")

    fields: dict[str, bytes] = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            raw_payload = part.get_payload(decode=False)
            payload = (
                raw_payload.encode("utf-8")
                if isinstance(raw_payload, str)
                else bytes(raw_payload)
            )
        fields[str(name)] = bytes(payload)
    return fields


class _StudioState:
    def __init__(
        self,
        ui_dir: Path,
        source_bytes: bytes | None,
        source_name: str,
        target_bytes: bytes | None,
        target_name: str,
        quiet: bool,
    ) -> None:
        self.ui_dir = ui_dir.resolve()
        self.source_bytes = source_bytes
        self.source_name = source_name
        self.target_bytes = target_bytes
        self.target_name = target_name
        self.quiet = quiet
        self.bridge = WorkerBridge()
        self.lock = threading.Lock()


class _StudioRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    @property
    def studio_state(self) -> _StudioState:
        return self.server.studio_state  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: object) -> None:
        if not self.studio_state.quiet:
            super().log_message(format, *args)

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8")

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return b""
        return self.rfile.read(length)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {"ok": True, "mode": "local-server", "version": "0.1.0"},
            )
            return

        if path == "/api/initial-pair":
            st = self.studio_state
            self._send_json(
                HTTPStatus.OK,
                {
                    "hasSource": st.source_bytes is not None,
                    "hasTarget": st.target_bytes is not None,
                    "sourceName": st.source_name,
                    "targetName": st.target_name,
                },
            )
            return

        if path == "/api/initial-source":
            data = self.studio_state.source_bytes
            if data is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "No initial source"})
                return
            self._send_bytes(HTTPStatus.OK, data, "model/gltf-binary")
            return

        if path == "/api/initial-target":
            data = self.studio_state.target_bytes
            if data is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "No initial target"})
                return
            self._send_bytes(HTTPStatus.OK, data, "model/gltf-binary")
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/load-pair":
            self._handle_load_pair()
            return
        if path == "/api/retarget":
            self._handle_retarget()
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown API endpoint: {path}"})

    def _handle_load_pair(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        body = self._read_body()
        try:
            fields = parse_multipart_form(ctype, body)
        except Exception as exc:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "code": "BAD_MULTIPART",
                    "message": str(exc),
                    "diagnostics": [],
                },
            )
            return

        pair_id = fields.get("pairId", b"default").decode("utf-8", errors="replace")
        src_bytes = fields.get("source")
        tgt_bytes = fields.get("target")
        if not src_bytes or not tgt_bytes:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "code": "MISSING_FIELDS",
                    "message": "Both 'source' and 'target' GLB files are required.",
                    "diagnostics": [],
                },
            )
            return

        st = self.studio_state
        with st.lock:
            result = st.bridge.load_pair(pair_id, src_bytes, tgt_bytes)
        out_load = dict(result)
        sprev = out_load.pop("sourcePreviewGlb", None)
        tprev = out_load.pop("targetPreviewGlb", None)
        if isinstance(sprev, (bytes, bytearray)):
            out_load["sourcePreviewBase64"] = base64.b64encode(bytes(sprev)).decode("ascii")
        if isinstance(tprev, (bytes, bytearray)):
            out_load["targetPreviewBase64"] = base64.b64encode(bytes(tprev)).decode("ascii")
        self._send_json(HTTPStatus.OK, out_load)

    def _handle_retarget(self) -> None:
        body = self._read_body()
        try:
            req = json.loads(body.decode("utf-8"))
        except Exception as exc:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "code": "BAD_JSON",
                    "message": str(exc),
                    "diagnostics": [],
                },
            )
            return

        pair_id = str(req.get("pairId", "default"))
        config_dict = req.get("config") or {}
        mapping_overrides = req.get("mappingOverrides")
        stages: list[dict[str, object]] = []

        def on_stage(stage: str, payload: dict[str, object]) -> None:
            stages.append({"stage": stage, "payload": payload})

        st = self.studio_state
        with st.lock:
            result = st.bridge.retarget_pair(
                pair_id,
                config_dict=config_dict,
                mapping_overrides=mapping_overrides,
                stage_callback=on_stage,
            )

        out = dict(result)
        out["stages"] = stages
        raw_bytes = out.pop("outputBytes", None)
        if isinstance(raw_bytes, (bytes, bytearray)):
            out["outputBase64"] = base64.b64encode(bytes(raw_bytes)).decode("ascii")
        prev_bytes = out.pop("outputPreviewGlb", None)
        if isinstance(prev_bytes, (bytes, bytearray)):
            out["outputPreviewBase64"] = base64.b64encode(bytes(prev_bytes)).decode("ascii")
        self._send_json(HTTPStatus.OK, out)

    def _serve_static(self, raw_path: str) -> None:
        ui_root = self.studio_state.ui_dir
        rel = raw_path.lstrip("/")
        if not rel or rel.endswith("/"):
            rel = f"{rel}index.html"

        candidate = (ui_root / rel).resolve()
        try:
            candidate.relative_to(ui_root)
        except ValueError:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Path traversal denied"})
            return

        if not candidate.is_file():
            # SPA root fallback only for extensionless client paths
            if "." not in Path(rel).name and (ui_root / "index.html").is_file():
                candidate = ui_root / "index.html"
            else:
                self._send_bytes(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain; charset=utf-8")
                return

        mime = _EXTRA_MIME_TYPES.get(candidate.suffix.lower())
        if mime is None:
            guessed, _ = mimetypes.guess_type(str(candidate))
            mime = guessed or "application/octet-stream"
        self._send_bytes(HTTPStatus.OK, candidate.read_bytes(), mime)


def create_studio_server(
    source: str | Path | None = None,
    target: str | Path | None = None,
    host: str = "127.0.0.1",
    port: int = 8765,
    ui_dir: str | Path | None = None,
    quiet: bool = True,
) -> tuple[ThreadingHTTPServer, str]:
    """Create a bound ThreadingHTTPServer for the bone-snap studio without blocking."""
    resolved_ui = Path(ui_dir) if ui_dir is not None else UI_DIST_DIR
    if not (resolved_ui / "index.html").is_file():
        raise FileNotFoundError(
            f"Bundled studio assets missing at '{resolved_ui}'. "
            "Build the frontend bundle into src/bone_snap/ui_dist first."
        )

    src_bytes, src_name = _read_optional_glb(source)
    tgt_bytes, tgt_name = _read_optional_glb(target)

    httpd = ThreadingHTTPServer((host, port), _StudioRequestHandler)
    httpd.daemon_threads = True
    httpd.studio_state = _StudioState(  # type: ignore[attr-defined]
        ui_dir=resolved_ui,
        source_bytes=src_bytes,
        source_name=src_name,
        target_bytes=tgt_bytes,
        target_name=tgt_name,
        quiet=quiet,
    )
    bound_host, bound_port = httpd.server_address[:2]
    url = f"http://{bound_host}:{bound_port}/"
    return httpd, url


def serve_studio(
    source: str | Path | None = None,
    target: str | Path | None = None,
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    """Start the local bone-snap browser studio server until interrupted."""
    httpd, url = create_studio_server(
        source=source,
        target=target,
        host="127.0.0.1",
        port=port,
        quiet=True,
    )
    print(f"bone-snap studio running at {url} (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.shutdown()
        httpd.server_close()
