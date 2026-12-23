"""Run one predeclared FC03 series on Linux. See plan.md."""
import asyncio
import json
import logging
import os
import platform
import resource
import sys
import time
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

EXPECTED = (750, 210, 1, 0, 800)
STRESS = [0, 500, 1000, 1800, 2200, 0]


async def measure(version, mode, rows, messages):
    from src.da.polling_engine import PollingEngine
    from src.simulator.virtual_plc import VirtualPLC

    class Probe(PollingEngine):
        async def _read_registers(self, writer, reader):
            self.error = None
            self.start_wall = time.time()
            self.ticks = [time.perf_counter_ns()]
            self.timer = loop.call_later(.001, self.beat)
            try:
                return await super()._read_registers(writer, reader)
            except Exception as exc:
                self.error = type(exc).__name__
                raise

        def beat(self):
            self.ticks.append(time.perf_counter_ns())
            self.timer = loop.call_later(.001, self.beat)

    loop = asyncio.get_running_loop()
    plc = VirtualPLC(port=0)
    plc._running = True  # Serve the initial registers without the physics task.
    server = await asyncio.start_server(plc._handle_client, plc.host, 0)
    port = server.sockets[0].getsockname()[1]
    poll = Probe(port=port, interval=1, timeout=2, retry_interval=1)
    queue = poll.bus.subscribe(replay_current=False)
    stress = mode == "stress"
    delays = STRESS if stress else [200 if mode == "load" else 0] * 6
    print(f"{version}   FC03 / {mode}   delay={delays if stress else delays[0]} ms")
    print("step      PLC ms  done    FC03 ms  period ms  gap ms  RSS MiB  tags  result")
    previous = None
    task = asyncio.create_task(poll.run())
    try:
        for i, delay in enumerate(delays):
            plc.response_delay = delay / 1000
            tags = [await queue.get() for _ in EXPECTED]
            end = time.perf_counter_ns()
            poll.timer.cancel()
            ticks = poll.ticks + [end]
            gap = max(b - a for a, b in zip(ticks, ticks[1:]))
            quality = "BAD" if poll.error else "GOOD"
            valid = (queue.empty() and [t.id for t in tags] == list(poll.tag_map.values())
                     and tuple(t.value for t in tags) == EXPECTED
                     and all(t.quality == quality and t.timestamp >= poll.start_wall for t in tags))
            correct = valid and poll.error == ("TimeoutError" if delay > 2000 else None)
            label = ("control" if i == 5 else f"S{i+1}") if stress else (str(i) if i else "warmup")
            duration = end - ticks[0]
            period = end - previous if previous else None
            previous = end
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            rows.append(dict(step=label, delay_ms=delay, complete=int(not poll.error),
                             error=poll.error, valid=correct, time_ns=duration, period_ns=period,
                             gap_ns=gap, beats=len(ticks)-2, peak_kib=rss,
                             tags=[[t.id, t.value, t.quality.value, t.timestamp] for t in tags],
                             log=messages.copy()))
            messages.clear()
            interval = f"{period / 1e6:.3f}" if period else "-"
            state = ("TIMEOUT" if poll.error else "OK") if correct else "FAIL"
            print(f"{label:8} {delay:7}   {int(not poll.error)}/1  {duration/1e6:9.3f}"
                  f"  {interval:>9} {gap/1e6:7.3f} {rss/1024:8.2f}  {quality:4}  {state}",
                  flush=True)
            if stress and not correct:
                break
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        poll.bus.unsubscribe(queue)
        plc.stop()
        server.close()
        await server.wait_closed()


def main(version, mode):
    if version not in ("568e17f", "92c5f5b") or mode not in ("base", "load", "stress"):
        raise ValueError("use VERSION base|load|stress")
    root = Path(os.environ["SOURCES"]) / version
    if not (root / "src/da/polling_engine.py").is_file():
        raise FileNotFoundError(root)
    sys.path.insert(0, str(root))
    messages, rows = [], []

    class Capture(logging.Handler):
        def emit(self, record):
            messages.append(f"{record.name} {record.levelname} {record.getMessage()}")

    logging.basicConfig(handlers=[Capture()], level=logging.WARNING)
    data = dict(version=version, mode=mode, argv=sys.argv, python=sys.version,
                kernel=platform.release(), start=datetime.now(timezone.utc).isoformat(),
                cpu=Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
                memory=Path("/sys/fs/cgroup/memory.max").read_text().strip(), rows=rows)
    output = Path(os.environ.get("RESULTS", "results"))
    output.mkdir(exist_ok=True)
    with (output / f"{version}-{mode}.json").open("x") as stream:
        try:
            asyncio.run(asyncio.wait_for(measure(version, mode, rows, messages), 25))
        finally:
            json.dump(data, stream, indent=2)
    if len(rows) != 6 or not all(r["valid"] for r in rows):
        sys.exit("Incomplete or unexpected result")
    if mode == "stress":
        print("Control OK: 5 fresh GOOD tags after timeout, same PollingEngine")
    else:
        ms = [r["time_ns"]/1e6 for r in rows[1:]]
        print(f"5/5 complete   median {median(ms):.3f} ms   range {min(ms):.3f} .. {max(ms):.3f} ms")


if __name__ == "__main__":
    main(*sys.argv[1:])
