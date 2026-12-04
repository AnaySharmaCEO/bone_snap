"""Build a pure-Python PEP 427 wheel (bone_snap-0.1.0-py3-none-any.whl) using stdlib only."""

from __future__ import annotations

import argparse
import base64
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sha256_record(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def build_pure_python_wheel(
    out_dir: Path,
    *,
    include_ui_dist: bool = False,
) -> Path:
    """Package ``src/bone_snap`` into a valid ``py3-none-any.whl``."""
    pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    ver_match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, re.MULTILINE)
    version = ver_match.group(1) if ver_match else "0.1.0"

    dist_name = "bone_snap"
    wheel_name = f"{dist_name}-{version}-py3-none-any.whl"
    dist_info = f"{dist_name}-{version}.dist-info"

    out_dir.mkdir(parents=True, exist_ok=True)
    wheel_path = out_dir / wheel_name
    pkg_src = ROOT / "src" / "bone_snap"

    records: list[tuple[str, str, int]] = []
    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(pkg_src.rglob("*")):
            if file_path.is_dir():
                continue
            rel = file_path.relative_to(ROOT / "src")
            if "__pycache__" in rel.parts or file_path.suffix == ".pyc":
                continue
            if not include_ui_dist and "ui_dist" in rel.parts:
                continue
            arcname = rel.as_posix()
            raw = file_path.read_bytes()
            zf.writestr(arcname, raw)
            records.append((arcname, _sha256_record(raw), len(raw)))

        metadata = (
            "Metadata-Version: 2.1\n"
            "Name: bone-snap\n"
            f"Version: {version}\n"
            "Summary: Pure-CS skeletal animation retargeting across .glb models.\n"
            "License: MIT\n"
            "Requires-Python: >=3.10\n"
            "Requires-Dist: numpy>=1.26.0\n"
        ).encode("utf-8")
        meta_arc = f"{dist_info}/METADATA"
        zf.writestr(meta_arc, metadata)
        records.append((meta_arc, _sha256_record(metadata), len(metadata)))

        wheel_meta = (
            "Wheel-Version: 1.0\n"
            "Generator: bone-snap-build-wheel\n"
            "Root-Is-Purelib: true\n"
            "Tag: py3-none-any\n"
        ).encode("utf-8")
        wheel_arc = f"{dist_info}/WHEEL"
        zf.writestr(wheel_arc, wheel_meta)
        records.append((wheel_arc, _sha256_record(wheel_meta), len(wheel_meta)))

        ep = "[console_scripts]\nbone-snap = bone_snap.cli:main\n".encode("utf-8")
        ep_arc = f"{dist_info}/entry_points.txt"
        zf.writestr(ep_arc, ep)
        records.append((ep_arc, _sha256_record(ep), len(ep)))

        rec_lines = [f"{name},{digest},{size}" for name, digest, size in records]
        rec_lines.append(f"{dist_info}/RECORD,,")
        rec_bytes = ("\n".join(rec_lines) + "\n").encode("utf-8")
        zf.writestr(f"{dist_info}/RECORD", rec_bytes)

    return wheel_path


def sync_frontend_dist_to_ui_dist() -> int:
    """Mirror built ``frontend/dist`` cleanly into ``src/bone_snap/ui_dist``."""
    dist_dir = ROOT / "frontend" / "dist"
    ui_dist = ROOT / "src" / "bone_snap" / "ui_dist"
    if not (dist_dir / "index.html").is_file():
        raise FileNotFoundError(
            f"Frontend build output not found at '{dist_dir}'. Run 'npm --prefix frontend run build' first."
        )
    shutil.rmtree(ui_dist, ignore_errors=True)
    shutil.copytree(dist_dir, ui_dist)
    return sum(1 for p in ui_dist.rglob("*") if p.is_file())


def verify_wheel_contents(wheel_path: Path, *, run_import_smoke: bool = False) -> None:
    """Validate PEP 427 wheel records, exclusion rules, and optional unpacked CLI smoke test."""
    with zipfile.ZipFile(wheel_path, "r") as zf:
        names = set(zf.namelist())
        if any("ui_dist" in name for name in names):
            raise RuntimeError(f"Wheel unexpectedly contains ui_dist assets: {wheel_path}")
        for required in (
            "bone_snap/__init__.py",
            "bone_snap/api.py",
            "bone_snap/bridge.py",
            "bone_snap/cli.py",
            "bone_snap/server.py",
        ):
            if required not in names:
                raise RuntimeError(f"Wheel missing required module '{required}'")

        if run_import_smoke:
            with tempfile.TemporaryDirectory() as tmp:
                zf.extractall(tmp)
                env = dict(os.environ)
                env["PYTHONPATH"] = tmp
                proc = subprocess.run(
                    [sys.executable, "-m", "bone_snap.cli", "--help"],
                    capture_output=True,
                    text=True,
                    env=env,
                    check=False,
                )
                if proc.returncode != 0 or "bone-snap" not in proc.stdout:
                    raise RuntimeError(f"Wheel CLI smoke test failed: {proc.stderr or proc.stdout}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and verify the pure-Python bone-snap wheel.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "frontend" / "public" / "py",
        help="Destination directory for the .whl file.",
    )
    parser.add_argument(
        "--sync-ui",
        action="store_true",
        help="Sync frontend/dist into src/bone_snap/ui_dist after building wheel.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run PEP 427 zip structure and extracted import/CLI smoke checks.",
    )
    args = parser.parse_args()

    dest = build_pure_python_wheel(args.out_dir, include_ui_dist=False)
    print(f"Built {dest} ({dest.stat().st_size} bytes)")
    if args.verify:
        verify_wheel_contents(dest, run_import_smoke=True)
        print("Verified wheel contents & unpacked CLI entrypoint")
    if args.sync_ui:
        count = sync_frontend_dist_to_ui_dist()
        print(f"Synced {count} files into src/bone_snap/ui_dist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
