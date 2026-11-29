"""Explicit diagnostic run for the DeadbandFilter boundary and its archive consumer."""

import asyncio
import gc
from pathlib import Path
import platform
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import active_count
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.core.bus import InMemoryBus
from src.core.deadband import DeadbandFilter
from src.core.models import Quality, Tag
from src.storage.database import Database
from src.storage.service import StorageService


def sample(value):
    return Tag("TEMP_01", value, value, Quality.GOOD)


def invalid_input():
    filter_ = DeadbandFilter(1.0)
    assert filter_.should_store(sample(20))
    observed = "no exception"
    try:
        filter_.should_store(None)
    except (AttributeError, TypeError) as error:
        observed = type(error).__name__
    stable = not filter_.would_store(sample(20)) and filter_.would_store(sample(22))
    passed = observed == "TypeError" and stable
    print(f"invalid input: {'PASS' if passed else 'FAIL'}; expected=TypeError; "
          f"actual={observed}; state_unchanged={stable}")
    return passed


async def failed_insert(path, show):
    database = Database(str(path))
    filter_ = DeadbandFilter(1.0)
    service = StorageService(InMemoryBus(), filter_, database)
    async with database:
        assert await service.process_tag(sample(20))
        connection = await database._get_connection()
        await asyncio.to_thread(connection.execute, """
            CREATE TEMP TRIGGER reject_diagnostic_insert BEFORE INSERT ON tag_history
            BEGIN SELECT RAISE(ABORT, 'diagnostic insert refusal'); END
        """)
        observed = None
        try:
            await service.process_tag(sample(22))
        except sqlite3.IntegrityError as error:
            observed = str(error)
        history = [item.value for item in await database.get_history("TEMP_01")]
        retry_allowed = filter_.would_store(sample(22))
        await asyncio.to_thread(connection.execute, "DROP TRIGGER reject_diagnostic_insert")
        assert await service.process_tag(sample(22))
        recovered = [item.value for item in await database.get_history("TEMP_01")]
        assert not connection.in_transaction
    closed = database._connection is None
    passed = (observed == "diagnostic insert refusal" and history == [20]
              and retry_allowed and recovered == [22, 20] and closed)
    if show or not passed:
        print(f"SQLite INSERT: {'PASS' if passed else 'FAIL'}; {observed}; "
              f"history_after_failure={history}; retry_allowed={retry_allowed}; "
              f"history_after_retry={recovered}; connection_closed={closed}")
    return passed


def snapshot(label):
    gc.collect()
    current, peak = tracemalloc.get_traced_memory()
    print(f"{label}: traced_current={current} bytes; traced_peak={peak} bytes; threads={active_count()}")


def main():
    tracemalloc.start(5)
    print(f"Python {platform.python_version()}; SQLite {sqlite3.sqlite_version}; "
          f"{platform.platform()}; tracemalloc frames=5; cycles=20")
    snapshot("idle")
    valid_faults = invalid_input()
    with TemporaryDirectory(prefix="mini-scada-0302-pz04-") as name:
        directory = Path(name)
        for i in range(20):
            used = asyncio.run(failed_insert(directory / f"fault-{i:02}.db", show=i == 0))
            valid_faults = valid_faults and used
            if i == 9:
                snapshot("after cycle 10")
        snapshot("after cycle 20")
        print("files after closing:", sorted(p.name for p in directory.iterdir()))
        assert not list(directory.glob("*-wal"))
        assert not list(directory.glob("*-shm"))
    snapshot("after cleanup")
    print(f"temporary directory removed: {not directory.exists()}")
    return int(not valid_faults)


if __name__ == "__main__":
    sys.exit(main())
