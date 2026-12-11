"""Compare archive transaction behavior on an exported project revision."""

import argparse
import asyncio
import sqlite3
import sys
from pathlib import Path


async def run(source, scenario, trace):
    sys.path.insert(0, str(source.resolve()))
    from src.core.models import Tag
    from src.storage.database import Database

    expected = [10, 30]
    async with Database(":memory:") as database:
        connection = await database._get_connection()
        if trace:
            await asyncio.to_thread(
                connection.set_trace_callback, lambda sql: print(f"sql={sql.strip()}")
            )
        await database.save_tag(Tag("temperature", 10, 1, "GOOD"))
        if scenario == "problem":
            await asyncio.to_thread(
                connection.execute,
                """
                CREATE TEMP TRIGGER fail_sample AFTER INSERT ON tag_history
                WHEN NEW.value = 20
                BEGIN SELECT RAISE(FAIL, 'controlled write failure'); END
                """,
            )
            rejected = False
            try:
                await database.save_tag(Tag("temperature", 20, 2, "GOOD"))
            except sqlite3.IntegrityError:
                rejected = True
            pending = connection.in_transaction
            visible = sorted(tag.value for tag in await database.get_history("temperature"))
            print(f"stage=after_failed_write rejected={rejected} transaction_open={pending} "
                  f"visible={visible} expected_visible=[10]")

        await database.save_tag(Tag("temperature", 30, 3, "GOOD"))
        actual = sorted(tag.value for tag in await database.get_history("temperature"))
        ok = actual == expected
        if scenario == "problem":
            ok = ok and rejected and not pending and visible == [10]
        print(f"stage=final scenario={scenario} expected={expected} actual={actual} "
              f"result={'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("scenario", choices=("normal", "problem"))
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    print(f"revision={args.source.name} scenario={args.scenario}")
    return asyncio.run(run(args.source, args.scenario, args.trace))


if __name__ == "__main__":
    raise SystemExit(main())
