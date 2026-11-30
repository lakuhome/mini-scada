"""Repeatable CPU, I/O, shared-state and polling experiments."""

import asyncio
import json
import os
import platform
import socket
import statistics
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Lock

from src.core.bus import InMemoryBus
from src.da.polling_engine import PollingEngine
from src.simulator.virtual_plc import VirtualPLC


PACKET = struct.pack(">HHHBBB5H", 1, 0, 13, 1, 3, 10, 750, 210, 1, 0, 800)
COUNT = 120000
REPEATS = 5


def decode(count):
    total = 0
    for _ in range(count):
        values = struct.unpack(">HHHBBB5H", PACKET)
        total += sum(values[-5:])
    return total


def timed(operation):
    start = time.perf_counter()
    result = operation()
    return time.perf_counter() - start, result


def summary(times):
    return {"min": min(times), "median": statistics.median(times), "max": max(times), "seconds": times}


def cpu():
    reference = decode(COUNT)
    workers_list = [0, *dict.fromkeys((1, 2, os.cpu_count() or 1))]
    samples = {str(workers): [] for workers in workers_list}
    for run in range(REPEATS + 2):
        for workers in workers_list:
            def operation():
                if workers == 0:
                    return decode(COUNT)
                chunks = [COUNT // workers] * workers
                chunks[0] += COUNT % workers
                with ProcessPoolExecutor(max_workers=workers) as executor:
                    return sum(executor.map(decode, chunks))

            duration, value = timed(operation)
            assert value == reference
            if run >= 2:
                samples[str(workers)].append(duration)
    return {workers: summary(times) for workers, times in samples.items()}


async def io_server(reader, writer):
    try:
        await reader.readexactly(1)
        await asyncio.sleep(0.03)
        writer.write(b"R")
        await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


async def io_trial(port, concurrency):
    semaphore = asyncio.Semaphore(concurrency)

    async def request():
        async with semaphore:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            try:
                writer.write(b"Q")
                await writer.drain()
                return await reader.readexactly(1)
            finally:
                writer.close()
                await writer.wait_closed()

    start = time.perf_counter()
    replies = await asyncio.gather(*(request() for _ in range(16)))
    assert replies == [b"R"] * 16
    return time.perf_counter() - start


def sync_io_trial(port):
    start = time.perf_counter()
    for _ in range(16):
        with socket.create_connection(("127.0.0.1", port), timeout=3) as connection:
            connection.sendall(b"Q")
            assert connection.recv(1) == b"R"
    return time.perf_counter() - start


async def io():
    server = await asyncio.start_server(io_server, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        samples = {str(limit): [] for limit in ("sync", 2, 4, 8)}
        for run in range(REPEATS + 2):
            for limit in ("sync", 2, 4, 8):
                duration = (await asyncio.to_thread(sync_io_trial, port) if limit == "sync"
                            else await io_trial(port, limit))
                if run >= 2:
                    samples[str(limit)].append(duration)
        return {limit: summary(times) for limit, times in samples.items()}
    finally:
        server.close()
        await server.wait_closed()


def race(locked):
    pending = {"temperature": []}
    ready = Barrier(2)
    lock = Lock()

    def update(value):
        if locked:
            with lock:
                pending["temperature"] = pending["temperature"] + [value]
        else:
            previous = pending["temperature"]
            ready.wait()
            pending["temperature"] = previous + [value]

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(update, (750, 800)))
    return sorted(pending["temperature"]) == [750, 800]


def shared():
    results = {}
    for locked in (False, True):
        durations, violations = [], 0
        for run in range(REPEATS + 2):
            start = time.perf_counter()
            passed = [race(locked) for _ in range(100)]
            elapsed = time.perf_counter() - start
            if run >= 2:
                durations.append(elapsed)
                violations += passed.count(False)
        results[str(locked)] = {**summary(durations), "violations": violations, "trials": REPEATS * 100}
    return results


def lock_cost():
    lock = Lock()
    results = {}
    for locked in (False, True):
        durations = []
        for run in range(REPEATS + 2):
            value = 0
            start = time.perf_counter()
            for _ in range(100000):
                if locked:
                    with lock:
                        value += 1
                else:
                    value += 1
            elapsed = time.perf_counter() - start
            assert value == 100000
            if run >= 2:
                durations.append(elapsed)
        results[str(locked)] = summary(durations)
    return results


async def poll_trial(interval):
    plc = VirtualPLC(port=0, response_delay=0.05)
    plc_task = asyncio.create_task(plc.run())
    while plc._server is None:
        await asyncio.sleep(0.001)
    bus = InMemoryBus()
    poller = PollingEngine(port=plc._server.sockets[0].getsockname()[1], interval=interval, timeout=1, bus=bus)
    events = bus.subscribe(replay_current=False)
    task = asyncio.create_task(poller.run())
    start = time.perf_counter()
    try:
        count = 0
        while count < 10:
            tag = await asyncio.wait_for(events.get(), 3)
            if tag.id == "Boiler_Temp_01" and tag.quality == "GOOD":
                count += 1
        return time.perf_counter() - start
    finally:
        task.cancel()
        plc.stop()
        plc_task.cancel()
        await asyncio.gather(task, plc_task, return_exceptions=True)


async def polling():
    samples = {str(interval): [] for interval in (0.1, 0.01)}
    for run in range(REPEATS + 2):
        for interval in (0.1, 0.01):
            duration = await poll_trial(interval)
            if run >= 2:
                samples[str(interval)].append(duration)
    return {interval: summary(times) for interval, times in samples.items()}


def main():
    import logging

    logging.disable(logging.CRITICAL)
    result = {"environment": {"python": sys.version, "platform": platform.platform(),
                              "processor": platform.processor(), "logical_cpus": os.cpu_count()},
              "cpu": cpu(), "io": asyncio.run(io()), "shared": shared(),
              "lock_cost": lock_cost(), "polling": asyncio.run(polling())}
    target = Path(__file__).with_name("results.json")
    target.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
