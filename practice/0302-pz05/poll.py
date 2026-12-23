"""One bounded local polling session, using the project's PLC and SQLite archive."""
import argparse
import asyncio
import json
import logging
import sqlite3
from pathlib import Path

from release import VERSION
from src.da.polling_engine import PollingEngine
from src.simulator.virtual_plc import VirtualPLC
from src.storage.database import Database


async def collect(samples, db_path):
    plc = VirtualPLC(host="127.0.0.1", port=0)
    server_task = asyncio.create_task(plc.run())
    try:
        async with asyncio.timeout(5):
            while plc._server is None:
                if server_task.done():
                    await server_task
                await asyncio.sleep(0.01)
        port = plc._server.sockets[0].getsockname()[1]
        poller = PollingEngine(port=port)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        count = 0
        try:
            async with Database(db_path) as db:
                for _ in range(samples):
                    await poller._read_registers(writer, reader)
                    poller.transaction_id += 1
                    for tag in poller.bus.get_all().values():
                        if tag.quality != "GOOD":
                            raise ValueError(f"Bad quality for {tag.id}")
                        await db.save_tag(tag)
                        count += 1
            return count
        finally:
            writer.close()
            await writer.wait_closed()
    finally:
        server_task.cancel()
        await asyncio.gather(server_task, return_exceptions=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"mini-poll {VERSION}")
    parser.add_argument("--config", type=Path, default=Path("/etc/mini-poll.json"))
    parser.add_argument("--db", default="/var/lib/mini-poll/history.db")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s", force=True)
    try:
        samples = json.loads(args.config.read_text(encoding="utf-8"))["samples"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        logging.error("stage=config file=%s error=%s", args.config, error)
        return 2
    if type(samples) is not int or not 1 <= samples <= 20:
        logging.error("stage=config samples=%r expected=1..20", samples)
        return 2
    try:
        count = asyncio.run(collect(samples, args.db))
    except (OSError, ValueError, EOFError, sqlite3.Error) as error:
        logging.error("stage=collect error=%s", error)
        return 1
    detail = f" tags={count // samples}" if VERSION == "1.1.0" else ""
    print(f"mini-poll {VERSION} FC03={samples} saved={count}{detail} status=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
