"""Build a deterministic archive. Run from the repository root."""
import gzip
import io
import sqlite3
import sys
import tarfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULES = ("core/bus", "core/models", "da/polling_engine",
           "simulator/virtual_plc", "storage/database")
if sys.version_info[:3] != (3, 12, 16) or sqlite3.sqlite_version != "3.46.1":
    raise SystemExit("Use the Linux amd64 image from runtime.lock")
version = sys.argv[1]
if version not in ("1.0.0", "1.1.0"):
    raise SystemExit("Choose 1.0.0 or 1.1.0")

app = io.BytesIO()
app.write(b"#!/usr/local/bin/python3 -I\n")
with zipfile.ZipFile(app, "w") as archive:
    for folder in ("src", "src/core", "src/da", "src/simulator", "src/storage"):
        archive.writestr(zipfile.ZipInfo(folder + "/__init__.py"), b"")
    for module in MODULES:
        path = f"src/{module}.py"
        archive.writestr(zipfile.ZipInfo(path), Path(path).read_bytes())
    archive.writestr(zipfile.ZipInfo("__main__.py"), (HERE / "poll.py").read_bytes())
    archive.writestr(zipfile.ZipInfo("release.py"), f'VERSION = "{version}"\n')
out = Path(f"mini-poll-{version}.tar.gz")
with gzip.GzipFile(str(out), mode="wb", mtime=0) as stream:
    with tarfile.open(fileobj=stream, mode="w") as tar:
        for name in ("mini-poll.pyz", "install.sh", "defaults.json", "runtime.lock"):
            data = app.getvalue() if name.endswith(".pyz") else (HERE / name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755 if name.endswith((".pyz", ".sh")) else 0o644
            tar.addfile(info, io.BytesIO(data))
print(out, out.stat().st_size, "bytes")
