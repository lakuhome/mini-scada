"""Capture a local FC03 loopback exchange with strace and /proc on Linux."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path


OUT = None
PORT = "15023"
active = {}


def wait_for(predicate):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.03)
    raise RuntimeError("Timed out waiting for the experiment")


def start(name, module, *args):
    trace = OUT / f"{name}.strace"
    journal = OUT / f"{name}.log"
    with journal.open("w", encoding="utf-8") as log:
        tracer = subprocess.Popen(
            [
                "strace", "-ff", "-tt", "-s", "32", "-yy",
                "-e", "trace=socket,bind,listen,connect,accept,accept4,sendto,recvfrom,shutdown,close",
                "-o", str(trace), sys.executable, "-u", "-m", module,
                "--port", PORT, *args,
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    try:
        children = Path(f"/proc/{tracer.pid}/task/{tracer.pid}/children")
        pid = int(wait_for(lambda: children.read_text().strip()).split()[0])
    except BaseException:
        try:
            os.killpg(tracer.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            tracer.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(tracer.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            tracer.wait()
        raise
    active[name] = (tracer, pid, journal)


def stop(name):
    tracer, pid, _ = active[name]
    if tracer.poll() is None:
        os.kill(pid, signal.SIGINT)
        tracer.wait(timeout=5)
    del active[name]


def wait_log(name, text, count=1):
    wait_for(lambda: active[name][2].read_text(encoding="utf-8").count(text) >= count)


def snapshot(stage):
    print(f"\n== {stage} ==")
    pids = [str(pid) for _, pid, _ in active.values()]
    subprocess.run(
        ["ps", "-p", ",".join(pids), "-o", "pid,stat,nlwp,rss,vsz,time,comm"],
        check=True,
    )
    for name, (_, pid, _) in active.items():
        descriptors = [entry for entry in Path(f"/proc/{pid}/fd").iterdir() if entry.is_symlink()]
        print(f"{name}: PID={pid} descriptors={len(descriptors)}")
        for entry in sorted(descriptors):
            print(f"  {entry.name} -> {entry.readlink()}")
    for line in subprocess.check_output(["ss", "-ntp"], text=True).splitlines():
        if f":{PORT}" in line:
            print(line)


def main():
    global OUT
    OUT = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        run_experiment()
    finally:
        for name in list(active):
            stop(name)


def run_experiment():
    print("Expected: absent PLC -> BAD; fragmented reply -> complete frame; PLC restart -> reconnect.")
    print("Expected: early client exit closes its socket; PLC stays listening.")
    start("poller", "src.da.polling_engine", "--interval", "0.2", "--debug")
    wait_log("poller", "quality: BAD")
    snapshot("before PLC")

    start("plc", "src.simulator.virtual_plc", "--fragment-delay", "0.1")
    wait_log("poller", "Received complete FC03 response", count=3)
    snapshot("active exchange")

    stop("plc")
    wait_log("poller", "quality: BAD", count=2)
    snapshot("PLC stopped")

    start("plc-restart", "src.simulator.virtual_plc")
    wait_log("plc-restart", "Replied with", count=2)
    snapshot("reconnected")
    stop("poller")
    wait_log("plc-restart", "Connection closed")
    snapshot("client stopped")


if __name__ == "__main__":
    main()
