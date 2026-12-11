"""Run installation and maintenance checks in fresh Docker resources."""

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def docker(*args, expected=0):
    result = subprocess.run(
        ["docker", *args], capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != expected:
        raise RuntimeError(f"docker {args}: {result.stdout} {result.stderr}")
    if expected and "PermissionError" not in result.stderr:
        raise RuntimeError(f"Expected OS access denial: {result.stderr}")
    return result.stdout.strip()


def check(label, actual, expected):
    print(f"{label}: expected={expected!r} actual={actual!r}", flush=True)
    if actual != expected:
        raise AssertionError(label)


def url(container, path):
    return "http://" + docker("port", container, "8000/tcp") + path


def request(address):
    with urllib.request.urlopen(address, timeout=3) as response:
        return response.read()


def wait_for(get, expected):
    for _ in range(60):
        try:
            if get() == expected:
                return
        except (urllib.error.URLError, KeyError, OSError):
            pass
        time.sleep(1)
    raise RuntimeError(f"Timed out waiting for {expected!r}")


def run(images, config):
    prefix = "mdk0302-pz05-" + uuid.uuid4().hex[:8]
    app, plc, other, ops = (prefix + "-" + part for part in ("app", "plc", "other", "ops"))
    data = prefix + "-data"
    backup = prefix + "-backup"
    network = prefix
    containers = []
    volumes = []
    network_created = False
    print(f"clean environment={prefix}; new containers, network, volumes", flush=True)

    def start(name, *args):
        docker("run", "-d", "--name", name, *args)
        if name not in containers:
            containers.append(name)

    def app_start(image, env):
        start(
            app, "--user", "nobody", "--network", network, "-p", "127.0.0.1::8000",
            "-v", f"{data}:/data", "--env-file", str(env), image,
        )
        address = url(app, "/api")
        wait_for(lambda: json.loads(request(address + "/health"))["status"], "ok")
        print(f"health=ok image={docker('inspect', app, '--format', '{{.Image}}')} url={address}", flush=True)
        return address

    def execute(user, code, *args, expected=0):
        return docker("exec", "--user", user, ops, "python", "-c", code, *args, expected=expected)

    def quality(address):
        tags = json.loads(request(address + "/tags"))["tags"]
        return sorted({tag["quality"] for tag in tags})

    with tempfile.TemporaryDirectory() as temp:
        env = Path(temp) / "scada.env"
        shutil.copyfile(config, env)
        try:
            start(other, "-p", "127.0.0.1::8000", images[0], "python", "-m", "http.server", "8000")
            other_url = url(other, "/")
            wait_for(lambda: b"Directory listing" in request(other_url), True)
            print(f"compatibility before installation: static HTTP server {other_url} status=200", flush=True)

            docker("network", "create", network)
            network_created = True
            for volume in (data, backup):
                docker("volume", "create", volume)
                volumes.append(volume)
            start(ops, "-v", f"{data}:/data", "-v", f"{backup}:/backup", images[0], "sleep", "infinity")
            execute("root", """
import os, pwd, sys
from pathlib import Path
archive=Path('/data/archive')
archive.mkdir(mode=0o700)
os.chown(archive, pwd.getpwnam('nobody').pw_uid, -1)
config=Path('/data/scada.env')
config.write_text(sys.argv[1])
config.chmod(0o600)
os.chown(config, pwd.getpwnam('daemon').pw_uid, -1)
""", env.read_text())
            start(plc, "--network", network, "--network-alias", "plc", images[0],
                  "python", "-m", "src.simulator.virtual_plc", "--host", "0.0.0.0")
            address = app_start(images[0], env)
            wait_for(lambda: quality(address), ["GOOD"])
            check("same static server and port after installation", b"Directory listing" in request(other_url), True)
            print(f"compatibility after installation: static={other_url} scada={address}", flush=True)

            attempts = (
                ("daemon", "read config", "open('/data/scada.env').read()", 0),
                ("daemon", "read archive", "open('/data/archive/scada.db').read(1)", 1),
                ("nobody", "read archive", "open('/data/archive/scada.db','rb').read(1)", 0),
                ("nobody", "modify config", "open('/data/scada.env','a').close()", 1),
            )
            for user, action, code, status in attempts:
                execute(user, "print(__import__('os').getuid()); " + code, expected=status)
                print(f"access user={user} action={action} exit={status}", flush=True)

            print("expected outage: PLC polling failed; tags BAD; recovery GOOD", flush=True)
            docker("stop", plc)
            wait_for(lambda: quality(address), ["BAD"])
            result = subprocess.run(["docker", "logs", app], capture_output=True, text=True, check=True)
            for line in (result.stdout + result.stderr).splitlines():
                if "PLC polling failed" in line or "All tags set to quality: BAD" in line:
                    print(line, flush=True)
            check("PLC diagnostic", "PLC polling failed" in result.stdout + result.stderr, True)
            docker("start", plc)
            wait_for(lambda: quality(address), ["GOOD"])
            print("PLC recovered: GOOD", flush=True)

            def limit():
                return json.loads(request(address + "/catalog"))["Temp_Setpoint_01"]["max"]

            check("original catalog max", limit(), 90)
            print("expected configured catalog max=85", flush=True)
            env.write_text(env.read_text().replace("[200,900]", "[200,850]"))
            config_hash = hashlib.sha256(env.read_bytes()).hexdigest()
            docker("rm", "-f", app)
            address = app_start(images[0], env)
            check("configured catalog max", limit(), 85)
            docker("rm", "-f", app)
            address = app_start(images[1], env)
            wait_for(lambda: quality(address), ["GOOD"])
            check("updated version label", docker("inspect", app, "--format",
                  '{{index .Config.Labels "org.opencontainers.image.version"}}'), "1.0.1")
            check("configuration SHA256", hashlib.sha256(env.read_bytes()).hexdigest(), config_hash)
            check("catalog max after update", limit(), 85)

            docker("stop", app)
            db = "/data/archive/scada.db"
            query = "SELECT tag_id,value,timestamp,quality FROM tag_history ORDER BY id"
            read = "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute(sys.argv[2]).fetchall())"
            original = execute("root", read, db, query)
            if original == "[]":
                raise AssertionError("Archive was empty before backup")
            execute("root", "import sqlite3,sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect('/backup/scada.db'))", db)
            execute("root", "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('DELETE FROM tag_history'); c.commit()", db)
            check("archive after controlled deletion", execute("root", read, db, query), "[]")
            execute("root", "import sqlite3,sys; sqlite3.connect('/backup/scada.db').backup(sqlite3.connect(sys.argv[1]))", db)
            restored = execute("root", read, db, query)
            check("restored archive SHA256", hashlib.sha256(restored.encode()).hexdigest(),
                  hashlib.sha256(original.encode()).hexdigest())
            docker("start", app)
            address = url(app, "/api")
            wait_for(lambda: json.loads(request(address + "/health"))["status"], "ok")
            print("health after recovery=ok", flush=True)
        except Exception:
            if app in containers:
                subprocess.run(["docker", "logs", "--tail", "30", app], check=False)
            raise
        finally:
            for name in reversed(containers):
                docker("rm", "-f", name)
            for name in volumes:
                docker("volume", "rm", name)
            if network_created:
                docker("network", "rm", network)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version_1")
    parser.add_argument("version_2")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("scada.env"))
    args = parser.parse_args()
    run((args.version_1, args.version_2), args.config)
