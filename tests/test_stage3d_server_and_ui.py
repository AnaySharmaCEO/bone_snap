"""Stage 3D verification tests: canonicalMatrix, L<->R mirror metadata, HTTP server, CLI, and studio bundle."""

from __future__ import annotations

import base64
import contextlib
import http.client
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import bone_snap  # noqa: E402
from bone_snap.cli import main as cli_main  # noqa: E402
from bone_snap.server import (  # noqa: E402
    UI_DIST_DIR,
    _StudioRequestHandler,
    _StudioState,
    create_studio_server,
    parse_multipart_form,
)
from test_stage3_ik_and_e2e import _run_validator  # noqa: E402


SAMPLES_DIR = ROOT / "frontend" / "public" / "samples"


def _build_multipart_payload(fields: dict[str, tuple[bytes, str | None]]) -> tuple[str, bytes]:
    boundary = "----BoneSnapUnitTestBoundary7f3a"
    chunks: list[bytes] = []
    for name, (data, filename) in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        if filename is not None:
            chunks.append(
                f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n".encode("ascii")
            )
        else:
            chunks.append(
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("ascii")
            )
        chunks.append(data)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return f"multipart/form-data; boundary={boundary}", b"".join(chunks)


class _InMemoryHTTPConnection:
    """In-process fake socket adapter driving BaseHTTPRequestHandler without opening TCP sockets."""

    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self._wfile = io.BytesIO()

    def makefile(self, mode: str, *args: object, **kwargs: object) -> io.BytesIO:
        _ = (args, kwargs)
        if "w" in mode:
            return self._wfile
        return self._rfile

    def sendall(self, data: bytes) -> None:
        self._wfile.write(data)


class _DummyServer:
    def __init__(self, studio_state: _StudioState) -> None:
        self.studio_state = studio_state


def _dispatch_http(
    server: _DummyServer,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> tuple[int, dict[str, str], bytes]:
    hdrs = {"Host": "localhost", "Connection": "close"}
    if body:
        hdrs["Content-Length"] = str(len(body))
    if headers:
        hdrs.update(headers)
    head_lines = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in hdrs.items()]
    raw_req = ("\r\n".join(head_lines) + "\r\n\r\n").encode("latin-1") + body
    conn = _InMemoryHTTPConnection(raw_req)
    _StudioRequestHandler(conn, ("127.0.0.1", 0), server)  # type: ignore[arg-type]

    class _RespSock:
        def __init__(self, data: bytes) -> None:
            self._buf = io.BytesIO(data)

        def makefile(self, mode: str, *args: object, **kwargs: object) -> io.BytesIO:
            _ = (mode, args, kwargs)
            return self._buf

    resp = http.client.HTTPResponse(_RespSock(conn._wfile.getvalue()))  # type: ignore[arg-type]
    resp.begin()
    resp_body = resp.read()
    resp_headers = {k.lower(): v for k, v in resp.getheaders()}
    return resp.status, resp_headers, resp_body


class TestStage3DStudioAndServer(unittest.TestCase):
    def test_canonical_matrix_and_mirror_indices_match_skeleton(self) -> None:
        src_bytes = (SAMPLES_DIR / "anim_hero_strut.glb").read_bytes()
        tgt_bytes = (SAMPLES_DIR / "char_sentinel_001.glb").read_bytes()

        for raw in (src_bytes, tgt_bytes):
            insp = bone_snap.inspect_glb(raw)
            sk = insp.skeleton
            mat = np.asarray(sk.canonical_matrix, dtype=np.float64).reshape(4, 4).T
            for j in sk.joints:
                wpos = j.bind_world_matrix[:3, 3]
                world_h = np.array([wpos[0], wpos[1], wpos[2], 1.0])
                mapped = (mat @ world_h)[:3]
                np.testing.assert_allclose(mapped, np.asarray(j.canonical_pos), atol=1e-4)

            by_node = {j.node_index: j for j in sk.joints}
            mirrored = [j for j in sk.joints if j.mirror_node_index is not None]
            self.assertGreaterEqual(len(mirrored), 8)
            for j in mirrored:
                partner = by_node[j.mirror_node_index]  # type: ignore[index]
                self.assertEqual(partner.mirror_node_index, j.node_index)
                self.assertAlmostEqual(j.canonical_pos[0], -partner.canonical_pos[0], delta=0.12)

    def test_multipart_form_parser_handles_binary_glb_bytes(self) -> None:
        src_bytes = (SAMPLES_DIR / "anim_hero_strut.glb").read_bytes()
        tgt_bytes = (SAMPLES_DIR / "char_mech_chibi.glb").read_bytes()
        ctype, body = _build_multipart_payload(
            {
                "pairId": (b"pair_test_42", None),
                "source": (src_bytes, "source.glb"),
                "target": (tgt_bytes, "target.glb"),
            }
        )
        parsed = parse_multipart_form(ctype, body)
        self.assertEqual(parsed["pairId"], b"pair_test_42")
        self.assertEqual(parsed["source"], src_bytes)
        self.assertEqual(parsed["target"], tgt_bytes)

    def test_bundled_ui_dist_and_wheel_exist_and_fit_limits(self) -> None:
        self.assertTrue((UI_DIST_DIR / "index.html").is_file(), "ui_dist/index.html missing")
        self.assertTrue((UI_DIST_DIR / "_headers").is_file(), "ui_dist/_headers missing")
        wheel_path = UI_DIST_DIR / "py" / "bone_snap-0.1.0-py3-none-any.whl"
        self.assertTrue(wheel_path.is_file(), f"Wheel missing from {wheel_path}")
        with zipfile.ZipFile(wheel_path, "r") as zf:
            names = set(zf.namelist())
            self.assertIn("bone_snap/api.py", names)
            self.assertIn("bone_snap/server.py", names)
            self.assertIn("bone_snap/cli.py", names)
            self.assertFalse(any("ui_dist" in n for n in names))

        total_bytes = sum(p.stat().st_size for p in UI_DIST_DIR.rglob("*") if p.is_file())
        self.assertLess(total_bytes, 25 * 1024 * 1024)

    def test_studio_http_server_endpoints_and_e2e_retarget(self) -> None:
        src_path = SAMPLES_DIR / "anim_hero_strut.glb"
        tgt_path = SAMPLES_DIR / "char_mech_chibi.glb"
        state = _StudioState(
            ui_dir=UI_DIST_DIR,
            source_bytes=src_path.read_bytes(),
            source_name=src_path.name,
            target_bytes=tgt_path.read_bytes(),
            target_name=tgt_path.name,
            quiet=True,
        )
        srv = _DummyServer(state)

        # 1. Static assets & traversal guard
        st, hdrs, body = _dispatch_http(srv, "GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", hdrs["content-type"])
        self.assertIn("bone-snap", body.decode("utf-8"))

        st, hdrs, body = _dispatch_http(srv, "GET", "/samples/default_snapped.glb")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs["content-type"], "model/gltf-binary")
        self.assertTrue(body.startswith(b"glTF"))

        st_trav, _, _ = _dispatch_http(srv, "GET", "/../../pyproject.toml")
        self.assertIn(st_trav, (403, 404))

        # 2. Health & initial-pair
        st, _, body = _dispatch_http(srv, "GET", "/api/health")
        self.assertEqual(st, 200)
        health = json.loads(body.decode("utf-8"))
        self.assertTrue(health["ok"])
        self.assertEqual(health["mode"], "local-server")

        st, _, body = _dispatch_http(srv, "GET", "/api/initial-pair")
        self.assertEqual(st, 200)
        init_meta = json.loads(body.decode("utf-8"))
        self.assertTrue(init_meta["hasSource"])
        self.assertTrue(init_meta["hasTarget"])
        self.assertEqual(init_meta["sourceName"], src_path.name)

        st, _, body = _dispatch_http(srv, "GET", "/api/initial-source")
        self.assertEqual(st, 200)
        self.assertEqual(body, src_path.read_bytes())

        # 3. POST /api/load-pair
        ctype, mp_body = _build_multipart_payload(
            {
                "pairId": (b"http_pair_1", None),
                "source": (src_path.read_bytes(), src_path.name),
                "target": (tgt_path.read_bytes(), tgt_path.name),
            }
        )
        st, _, body = _dispatch_http(
            srv,
            "POST",
            "/api/load-pair",
            headers={"Content-Type": ctype},
            body=mp_body,
        )
        self.assertEqual(st, 200)
        loaded = json.loads(body.decode("utf-8"))
        self.assertTrue(loaded["ok"])
        self.assertEqual(len(loaded["targetInspection"]["canonicalMatrix"]), 16)
        self.assertGreater(loaded["mapping"]["overallConfidence"], 0.85)

        # 4. POST /api/retarget
        ret_body = json.dumps(
            {
                "pairId": "http_pair_1",
                "config": {
                    "ik_foot_lock": True,
                    "root_motion_mode": "in_place",
                    "rest_pose_align": True,
                },
            }
        ).encode("utf-8")
        st, _, body = _dispatch_http(
            srv,
            "POST",
            "/api/retarget",
            headers={"Content-Type": "application/json"},
            body=ret_body,
        )
        self.assertEqual(st, 200)
        ret_json = json.loads(body.decode("utf-8"))
        self.assertTrue(ret_json["ok"])
        self.assertEqual([s["stage"] for s in ret_json["stages"]], ["scan", "map", "align", "ik", "pack"])
        out_glb = base64.b64decode(ret_json["outputBase64"])
        self.assertTrue(out_glb.startswith(b"glTF"))
        self.assertIn("bone_snap.retarget", ret_json["pythonCode"])
        _run_validator({"studio_server_out": out_glb})

        # 5. Also verify server instantiation & clean close
        httpd, bound_url = create_studio_server(
            source=src_path,
            target=tgt_path,
            host="127.0.0.1",
            port=0,
            quiet=True,
        )
        try:
            self.assertTrue(bound_url.startswith("http://127.0.0.1:"))
        finally:
            httpd.server_close()

    def test_cli_inspect_retarget_and_error_handling(self) -> None:
        src_path = SAMPLES_DIR / "anim_hero_strut.glb"
        tgt_path = SAMPLES_DIR / "char_sentinel_001.glb"

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["inspect", str(tgt_path), "--json"])
        self.assertEqual(rc, 0)
        insp_json = json.loads(buf.getvalue())
        self.assertAlmostEqual(insp_json["armatureScale"], 0.01, places=4)
        self.assertEqual(insp_json["forwardAxis"], "-Z")

        text_buf = io.StringIO()
        with contextlib.redirect_stdout(text_buf):
            rc_txt = cli_main(["inspect", str(tgt_path)])
        self.assertEqual(rc_txt, 0)
        self.assertIn("Joints:", text_buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "cli_out.glb"
            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                rc2 = cli_main(
                    ["retarget", str(src_path), str(tgt_path), "-o", str(out_file), "--json"]
                )
            self.assertEqual(rc2, 0)
            self.assertTrue(out_file.is_file())
            rep_json = json.loads(out_buf.getvalue())
            self.assertGreater(rep_json["overallConfidence"], 0.8)
            _run_validator({"cli_out": out_file.read_bytes()})

            out_txt_file = Path(tmp) / "cli_out_txt.glb"
            out_txt_buf = io.StringIO()
            with contextlib.redirect_stdout(out_txt_buf):
                rc3 = cli_main(["retarget", str(src_path), str(tgt_path), "-o", str(out_txt_file)])
            self.assertEqual(rc3, 0)
            self.assertIn("Wrote", out_txt_buf.getvalue())

        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            rc_err = cli_main(["inspect", str(ROOT / "missing_file_xyz.glb")])
        self.assertEqual(rc_err, 2)


if __name__ == "__main__":
    unittest.main()
