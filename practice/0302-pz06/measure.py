import argparse
import asyncio
import platform
import resource
import sqlite3
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter, process_time

MODES = {"base": (1, 200, 1.0, 100), "load": (8, 400, 3.0, 100)}


async def measure(db, workers, count):
    expected = list(range(999, 899, -1))

    async def worker(n):
        for _ in range(n):
            tags = await db.get_history("temperature", 100, 900, 999)
            if [(t.value, t.timestamp, str(t.quality.value)) for t in tags] != [
                (i, i, "GOOD") for i in expected
            ]:
                raise RuntimeError("Incorrect history")

    started, cpu_started = perf_counter(), process_time()
    await asyncio.wait_for(asyncio.gather(*(
        worker(count // workers + (i < count % workers)) for i in range(workers)
    )), timeout=15)
    return perf_counter() - started, process_time() - cpu_started


async def run(revision, stress):
    sys.path.insert(0, str(revision.resolve()))
    from src.storage.database import Database

    print(f"revision={revision.name} python={platform.python_version()} sqlite={sqlite3.sqlite_version}", flush=True)
    with tempfile.TemporaryDirectory() as directory:
        async with Database(str(Path(directory) / "history.db")) as db:
            def seed():
                with sqlite3.connect(db.db_path) as connection:
                    connection.executemany(
                        "INSERT INTO tag_history(tag_id,value,timestamp,quality) VALUES (?,?,?,?)",
                        (("temperature", i, i, "GOOD") for i in range(1000)),
                    )
            await asyncio.to_thread(seed)
            wall, cpu = await measure(db, 1, 20)
            print(f"warmup completed=20 wall_s={wall:.6f} cpu_s={cpu:.6f}")
            for name, (workers, count, wall_limit, rss_limit) in MODES.items():
                samples = []
                for i in range(1, 6):
                    wall, cpu = await measure(db, workers, count)
                    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
                    samples.append((wall, rss))
                    print(f"mode={name} repeat={i} workers={workers} completed={count} rows_per_call=100 wall_s={wall:.6f} cpu_s={cpu:.6f} rss_mib={rss:.3f} correct=true")
                times, peaks = zip(*samples)
                median, peak = statistics.median(times), max(peaks)
                print(f"summary mode={name} median_s={median:.6f} min_s={min(times):.6f} max_s={max(times):.6f} peak_mib={peak:.3f} wall_limit_s={wall_limit} rss_limit_mib={rss_limit} accepted={median <= wall_limit and peak <= rss_limit}")
            if stress:
                for workers in (16, 32, 64):
                    try:
                        wall, cpu = await measure(db, workers, 800)
                    except (TimeoutError, RuntimeError) as error:
                        print(f"stress workers={workers} stopped={type(error).__name__}")
                        break
                    print(f"stress workers={workers} completed=800 wall_s={wall:.6f} cpu_s={cpu:.6f} correct=true")
                wall, _ = await measure(db, 1, 20)
                print(f"recovery workers=1 completed=20 wall_s={wall:.6f} correct=true")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("revision", type=Path)
    parser.add_argument("--stress", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.revision, args.stress))
